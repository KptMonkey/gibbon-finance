# modules/ing

## Purpose
Parses ING "Wertpapierabrechnung" PDFs (securities settlement notes) into `Event` rows. Both
sells (Verkauf) and buys (Kauf, including `Kauf aus Sparplan`) are supported. It also parses
Depotauszug (depot statement) PDFs into a `Statement`.

It is not responsible for dividend or transfer documents, which are not supported yet. It does
not decide tax or FIFO matching.

## Interface
- `parse(pdf: Path | bytes, source_file: str) -> list[Event]`: PDF to events. Called by
  `importer.import_folder`.
  Returns `[]` for a Depotauszug (it holds no trades), after parsing and checking it (below).
- `parse_text(text: str, source_file: str) -> list[Event]`: text to events. Called by `parse` and the tests.
- `parse_statement(pdf: Path | bytes, source_file: str) -> Statement`: PDF to a depot statement.
  Called by `src/gibbon_finance/reconcile.py`.
- `parse_statement_text(text: str, source_file: str) -> Statement`: text to a statement. Raises
  `UnsupportedDocumentError` if the text is not a Depotauszug.
- `pdf.extract_text(pdf: Path | bytes) -> str`: pdfplumber text, one line per printed line. Called by `parse`.
- `verkauf.parse_verkauf(text, source_file) -> Event`: one sell document. Called by `parse_text`.
- `kauf.parse_kauf(text, source_file) -> Event`: one buy document (either Kauf title). Called by `parse_text`.
- `depotauszug.parse_depotauszug(text, source_file) -> Statement`: one Depotauszug, any number of
  pages. Called by `parse_statement_text`.
- `settlement.parse_settlement(text, source_file, kind, direction, realized_gain=...) -> Event`:
  every step a buy and a sell share. `kauf.py` and `verkauf.py` give their direction; `verkauf.py`
  also the reader of the realised gain.
- `costs.parse_cost_block(lines, currency) -> Costs`: the shared cost-block parser,
  used by `settlement.py`.
- `costs.verify_subtotal(gross, costs, *, direction) -> None`: checks a `Zwischensumme` line
  against the running subtotal, if one was present. `direction` is `"debit"` (buy) or `"credit"` (sell).
- `fields.py`: helpers shared by the trade parsers. `parse_trade_header(lines) -> TradeHeader`
  reads the order, ISIN, name, quantity, price, venue and date; `first_match` and `amount`
  are the label search and the currency-checked amount. The error field names come from
  `core.errors.invalid_fields`.
  `NUM` is the German amount pattern.

## How it works
1. `pdf.extract_text` joins the text of all pages with newlines.
2. `parse_text` first checks `STATEMENT_TYPE` (`Depotauszug per DD.MM.YYYY`, or the bare title
   `Jahresdepotauszug`). A match parses the body with `parse_depotauszug` and returns `[]` — a
   statement holds no trades, and this keeps the trade routing below untouched. The parse
   result is discarded; its `ParseError` or `ChecksumError` reaches the importer, so a statement
   the dashboard would reject (`inputs.load_statements` parses the same file) fails the import
   instead, before any store write or fetch. The import is all-or-nothing, so such a file blocks
   new trades until it is fixed or moved away. Otherwise it finds `Wertpapierabrechnung
   (Kauf aus Sparplan|Verkauf|Kauf)` (longest alternative first, so `Kauf aus Sparplan` is not
   swallowed by the shorter `Kauf`). `Verkauf` routes to `parse_verkauf`; either Kauf title routes
   to `parse_kauf`. No match raises `UnsupportedDocumentError("Unknown ING document")`.
3. `settlement.parse_settlement` strips each line, then finds each value by its label at the start of a line.
   `fields.parse_trade_header` reads the shared header. The date line must carry the execution
   time (`Ausführungstag / -zeit DD.MM.YYYY um HH:MM:SS Uhr`); without it the parser raises
   `ParseError("Missing field: Ausführungstag / -zeit")`. The time becomes `Event.time`.
   A `Kurswert` not in EUR raises `UnsupportedDocumentError("Foreign-currency trades are not
   supported")`, so the import reports that file as failed.
   A sell (`credit`) rejects `Endbetrag zu Ihren Lasten`, a buy (`debit`) rejects
   `Endbetrag zu Ihren Gunsten`: each is the other document's net line.
4. The cost block is every line between `Kurswert` and the net line. `costs.parse_cost_block`
   is the only place that knows the labels (Provision, Courtage, Handelsplatzgebühr,
   Kapitalertragsteuer, Solidaritätszuschlag, Zwischensumme); any other line raises `ParseError`
   without the line (extracted text stays out of messages: a currency mismatch says "X is not in EUR", and a position's check is named by its number, not its ISIN). `fee` is the sum of Provision + Courtage + Handelsplatzgebühr.
5. `Zwischensumme` is a subtotal, not a cost. `verify_subtotal` checks it against `gross + fee`
   (buy) or `gross − fee − kapst − soli` (sell); a mismatch raises `ParseError`.
6. It builds one `Event` (`event_id = "ing:<order>"`) and calls `verify()`.
7. `parse_statement_text` checks `STATEMENT_TYPE`; a non-match raises
   `UnsupportedDocumentError("Not an ING Depotauszug")`. A match calls `parse_depotauszug`.
8. `parse_depotauszug` finds the statement date (`Depotauszug per DD.MM.YYYY`, or, for the
   year-end statement, a date embedded with no spaces inside a prose sentence:
   `zumDD.MM.YYYYabgeschlossene`). It then scans for the position table — marked by
   `Stücke/Nominale Wertpapier-Informationen Kurs Kurswert` followed by `Devisenkurs` — on each
   page. Inside that span, any line that is not a recognised position row, `Verwahrart:`,
   `Lagerland:`, a page subtotal (`Übertrag Kurswert`) or the grand total
   (`Anzahl Posten: N Gesamtkurswert`) raises `ParseError` naming the line's position, not its
   text. Outside that span (the intro paragraph, the address block, the legal footer), nothing is
   validated — those lines are never extracted, so there is nothing to anchor on.
9. Each position row is three lines: `<qty> Stück <name-part-1> <price> <CCY> <market_value> EUR`,
   a continuation line with the rest of the name, then `ISIN (WKN): <isin> (<wkn>)`, optionally
   followed by `Verwahrart:`/`Lagerland:`. `Kurswert` (market value) is always EUR; `Kurs` (price)
   is usually EUR but a few foreign stocks print it in their native currency (`CCY` captured
   explicitly) — see Known gaps. Per position, if the price is EUR, it is checked against the
   market value with `core.within_print_tolerance`. The grand total line is required (a cut-off
   statement has none, and raises `ParseError`); it must equal `sum(market_value)` exactly, and its
   `Anzahl Posten` count must equal the number of positions (`position_count`). Failing checks
   raise `ChecksumError`.

## Decisions and reasons
- **Labels anchor the values, not line positions.** pdfplumber merges and splits lines
  differently for each PDF. A label match survives that. Rejected: fixed line numbers.
- **German numbers and dates.** `1.000,00` is one thousand; the dot groups, the comma is the
  decimal point. Prices can have three decimals (`45,005`). Dates are `dd.mm.yyyy`. All samples
  are in EUR.
- **Ausführungstag is the event date.** Not Datum (the print date) and not Valuta (the
  settlement date). The sale happens on the execution day.
- **Order number with suffix.** The printed number is `100000007.001`. The suffix counts partial
  fills of one order. Each PDF is one event, so partial fills stay separate. Aggregating them
  by order is a later iteration.
- **Strict cost block.** Unknown lines fail loudly. A new fee would otherwise silently break the
  net amount, and the checksum would catch it only after a guess. Fail first, extend later.
- **Cost-block code is shared, not duplicated.** `costs.py` holds the labels and the fee-sum once,
  so a Verkauf and a Kauf line cannot drift apart. `direction` picks the net-line side without the
  caller branching on document type.
- **Multiple fee lines sum into one `Event.fee`.** An exchange sell can show Courtage,
  Handelsplatzgebühr and Provision. They are summed because the net checksum holds exactly
  (`12,00 − 7,60 = 4,40`) and no feature needs the split. Separate columns were rejected: three
  more fields and a type regeneration for information nothing consumes.
- **`Zwischensumme` is verified, not just skipped.** It is a free checksum on the cost block: all
  sampled files that have it show no fee, so `subtotal == gross ± fee` must hold. Treating it as a
  fee would double-count; ignoring it silently would waste a check that catches a parser error.
- **Buy document-type regex.** `Wertpapierabrechnung\s+(Kauf aus Sparplan|Verkauf|Kauf)`, longest
  alternative first. Regex alternation tries left to right, so `Kauf` before `Kauf aus Sparplan`
  would match the prefix and hide the longer title.
- **Page 2 fields.** `Veräußerungsgewinn nach Differenzmethode` (or `Veräußerungsverlust`, a
  loss) is stored as `realized_gain_ing`, negative for a loss. A `Gewinn` printed negative or a
  `Verlust` printed positive raises `ParseError` — the label and the sign must agree. It is
  informational and is compared with our own FIFO later. It is not part of the checksum.
- **Depotauszug title detects two variants.** `Depotauszug per DD.MM.YYYY` (periodic) and the
  bare `Jahresdepotauszug` (year-end, no date on the title line — only in a prose sentence). Both
  route to the same parser; the position-table format is identical.
- **A statement position priced in a foreign currency keeps its quantity and market value, not
  its price.** One position (a small Canadian stock in the fixture) prints `Kurs` in CAD with the FX rate
  spilled onto the continuation line by pdfplumber's column layout — a rendering artifact, not a
  new column. Converting it would need FX math, out of scope; dropping the position would break
  statement-quantity reconciliation, which needs every real holding. `price` is left `None` for
  that position (no tolerance check for it); `qty`, `market_value`, `name`, `isin` are kept as
  printed. User decision.
- **Statement rows are strictly anchored only inside the position table.** The intro paragraph,
  address block and legal footer are never classified; see How it works. This mirrors the
  trade parsers (labels anchor values, not line positions) rather than demanding a shape for
  every line in the document.
- **The QuSt credit is ignored on purpose.** `Auf Kapitalertrag angerechn. ausl. QuSt` lowers
  the tax base. It is not a cash item on the sell, so it is not stored and `withholding_tax` is 0.
  Storing it would break the cash checksum and count it twice later.
- **Other page-2 lines are ignored.** Loss pots (`Verrechnungstopf`), tax base lines and
  `Sparer-Pauschbetrag` do not affect the event. We do not model them yet.
- **Currency must match.** Every amount in the cost block must be in the currency of `Kurswert`.
  Otherwise `ParseError`. A `Kurswert` that is not EUR is refused first, with
  `UnsupportedDocumentError`.

## Invariants and gotchas
- `source_file` is a bare file name (the importer passes `pdf.name`).
- The name can wrap onto a second line. For both document types, the continuation lines run up
  to the `Nominale` line. Parts are joined with one space.
- `Ordernummer` appears on both pages. The first match is used.
- `Kurs` must not match `Kurswert`. The `Kurs` pattern requires whitespace after `Kurs`.
- `Endbetrag zu Ihren Lasten` on a sell, or `Endbetrag zu Ihren Gunsten` on a buy, raises
  `ParseError`: each means the document was routed to the wrong parser.
- Kapitalertragsteuer and Solidaritätszuschlag are optional. A missing `Provision` line means fee 0.
  The checksum still guards the net amount. A Kauf never has Kapitalertragsteuer or
  Solidaritätszuschlag in the samples; the fields exist on `Event` but are always 0 for a buy.
- A `Kauf aus Sparplan` buys a fixed amount, so its quantity is fractional (up to 5 dp). A plain
  `Kauf` is usually a whole quantity (2 dp), except one sample with a fractional bond quantity.
- A fractional residual sell is its own document with its own order number (for example `…09`
  next to the main order `…08`). It is parsed as an independent event; the importer does not merge it.
- A buy's `Diese Order wurde mit … Rabatt …` line sits after `Endbetrag`, outside the cost block,
  and is not matched by anything — it is simply never reached.
- The sample documents are these ING layouts. The parser was built on them, nothing else:
  - `verkauf_kapst`: Verkauf of a foreign stock, no QuSt on page 2.
  - `verkauf_quellensteuer`: Verkauf of a foreign stock, with QuSt credit and Verrechnungstopf lines.
  - `verkauf_courtage`: Courtage + Handelsplatzgebühr + Provision, a realised loss (no
    `Veräußerungsgewinn` line, so `realized_gain_ing` is `None`).
  - A Verkauf with `Zwischensumme` and no fee, and a fractional residual order number.
  - `kauf_whole`: plain Kauf with Provision.
  - A Kauf with `Zwischensumme` and no fee (whole quantity).
  - A `Kauf aus Sparplan` with `Zwischensumme` and no fee (fractional quantity).
  - A `Kauf aus Sparplan` with Provision (fractional quantity).
- Depotauszug layout facts (from `tests/fixtures/ing/depotauszug_{1,2,3,4}.txt`):
  - Title: `Depotauszug per DD.MM.YYYY` (periodic) or bare `Jahresdepotauszug` (year-end,
    quarter/year-end date only in a prose sentence).
  - Header block repeats on every page: `Depotinhaber:`, `Direkt-Depot Nr.:`, `Datum:` (the print
    date, not used), `Seite: N von M`.
  - Table header `Stücke/Nominale Wertpapier-Informationen Kurs Kurswert` then `Devisenkurs`,
    once per page.
  - A position is exactly three lines (qty/name/price/market-value, a name continuation, the ISIN
    line), optionally followed by a paired `Verwahrart:`/`Lagerland:` (present for non-German
    custody, e.g. US/GB/CA stocks; absent for DE custody).
  - Quantities: whole (2 dp) or fractional (up to 5 dp, ETFs and Sparplan lots). No row has been
    seen split across a page break.
  - Each non-final page ends with `Übertrag Kurswert <subtotal> EUR` (not checked); the final
    page ends with `Anzahl Posten: <n> Gesamtkurswert <total> EUR` (checked: must equal the sum
    of all `market_value`s exactly).
  - One position prints `Kurs` in a foreign currency (not EUR) — see Decisions.

## How to extend
When the user supplies a new PDF:
1. Add the strings to `data/redact.txt`, then run `just fixture PDF NAME`.
2. Read the fixture (never the PDF). Note the real line layout.
3. Write the test with the expected values first (test-first).
4. Add the regex for the new line, and a column on `Event` if it needs one. Then run `just types`.
5. Extend the cost-block rule if the line is a cost. Otherwise add it as informational.
6. Run `just check`, then update this file in the same change.

For a new document type (Depotauszug): add a file next to `verkauf.py`/`kauf.py`, extend
`DOCUMENT_TYPE` in `__init__.py`, and add its fixture first. For a new cost label: add it to
`costs.py` only — both document types pick it up.

## Known gaps
- Kirchensteuer: not seen in the samples. It fails loudly until the user supplies a PDF.
- Foreign-currency trades are refused on purpose (`UnsupportedDocumentError`), because the ledger
  holds EUR only. Supporting them needs FX handling in `Event` and the ledger.
- Altbestand (old stock) without a `Veräußerungsgewinn` line: `realized_gain_ing` is `None`.
  Confirm with a sample.
- Dividend, corporate-action and transfer documents: format unknown.
- No module-level dedup of the main-order/Bruchstücksorder pair or of `.002` partial fills.
  Each document is one event by design; a later iteration decides whether to merge them.
