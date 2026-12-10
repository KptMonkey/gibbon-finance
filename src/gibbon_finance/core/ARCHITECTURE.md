# core

## Purpose
`core` holds the shared finance types and rules: German number and date parsing, the `Event`
row type, the `Statement` row type, the arithmetic checks, and the error types. Every source
module returns `Event`, and the checks run on `Event`, so the rules are written once.

`core` does not read PDFs, does not know about banks, and does not serve HTTP. It imports
nothing from `modules` or `api`.

## Interface
- `Event`, `EventType`: the one row type for all sources. Used by `modules/*` (build it), `store`
  (keeps it) and `ledger` and `analytics` (compute from it).
- `Statement`, `StatementPosition`: a depot statement's holdings as of one date. Same cross-bank
  shape as `Event` — built by `modules/ing/depotauszug.py`, consumed by `ledger.check_statement`.
- `Check`: one arithmetic check result. Used by `modules/*` (through `verify`) and `api` (the
  `checks` of an `ApiError`).
- `trade_checks(event) -> list[Check]`: runs the checks without raising. Called by `verify` and
  the tests.
- `verify(event) -> list[Check]`: runs the checks and raises `ChecksumError` on failure. Called by
  the parsers and by `store` when it reads.
- `within_print_tolerance(qty, price, amount) -> bool`: true if `amount` is within rounding
  distance of `qty × price`. Extracted from the sell/buy gross check so `depotauszug.py` can reuse
  it for a statement position's market value.
- `parse_de_decimal(s) -> Decimal`, `parse_de_date(s) -> date`: called by the parsers.
- `errors.invalid_fields(validation_error)`: the failing field names of a Pydantic model, joined by
  commas, never the values. Used by every reader that turns a `ValidationError` into its own error.
- `ParseError`, `UnsupportedDocumentError`, `ChecksumError`: raised by parsers. Caught per file
  by `importer`, and by the exception handlers of `api`.
- `files.write_atomically(path, content)` and `files.stage(path, content)`: the one place that
  writes a data file. A temp file `.{name}-<random>.tmp` next to the target, then `os.replace`. The
  leading dot keeps the temp file from matching a picture name, `*.csv` or `*.json`. `stage`
  returns the temp file for a caller that renames later (`market.cache.write_ticker`, two files
  at once). Used by `store`, `market`, `goals` and `jsonfile`.
- `jsonfile.read_json(path, error)`, `write_json(path, content)` (atomic, via `files`) and
  `describe(validation_error)` (keys and positions, never values): the JSON files the API writes.
  Used by `strategies` and `exposure`.

## How it works
1. A parser turns German text into `Decimal` and `date` with `numbers.py`.
2. It builds an `Event` (Pydantic validates types, patterns and signs).
3. It calls `verify(event)`. For `buy` and `sell`, `checks.py` runs two checks:
   - `net_amount` must equal the formula from `gross_amount`, `fee`, `kapst`, `soli` (exact).
   - `gross_amount` must be within a tolerance of `qty × price`.
4. A failing check raises `ChecksumError` with all checks attached. The importer reports it per
   file; one that leaves an API endpoint becomes a 422.
5. `dividend` has no checks yet. `trade_checks` returns `[]`.

## Decisions and reasons
- **One shared `Event` type.** Every source produces the same shape, so the ledger and the UI
  never branch on the bank. The field order is the future `events.csv` column order, so changing
  the order changes the CSV format.
- **`Decimal` everywhere, kept at printed precision.** `"2,00"` becomes `Decimal("2.00")`, so the
  exponent survives. Floats break exact checksums. Pydantic serialises `Decimal` as a JSON string,
  so no float rounding happens in transit.
- **Sign convention.** `qty`, all amounts and taxes are ≥ 0. `type` gives the direction. The ledger
  applies signs later. This matches the PDF.
- **`event_id` is `f"{source_module}:{order_number}"`, e.g. `ing:100000007.001`.** The `.001`
  suffix stays, so partial fills of one order stay separate. Rejected: dropping the suffix. Two
  fills of one order would then collide. Core does not build the id; the parser does.
- **`withholding_tax` is 0 on sells.** A foreign withholding tax credit ("angerechn. ausl. QuSt")
  lowers the tax base. It is not cash. Storing it on a sell would break the cash checksum and
  count it twice later. The column exists for dividends.
- **Checks work on `Event`, not on PDF text.** One implementation serves every bank and the API.
  Rejected: checks in the parser text, and a second copy in TypeScript.
- **Exact formulas.**
  - Sell: `net = gross − kapst − soli − fee`. Buy: `net = gross + fee`. Both exact, because the
    cash amounts are printed to the cent.
  - Gross: `|gross − qty × price| ≤ qty × 0.5 × 10^exp(price) + 0.01`. The printed price is
    rounded to its last digit, so `qty × price` is only approximate. The tolerance comes from
    the printed precision, not a magic number. The Sparplan buy (1.28558 × 54.45 ≈ 70.00) passes
    with this rule.
- **Error hierarchy.** `ParseError` means the document is wrong or contains a line we have not
  seen. `UnsupportedDocumentError` (a subclass) means a known document type we do not parse, or an
  unknown one. `ChecksumError` means the numbers do not add up. It is not a `ParseError`, so the
  API can report "the numbers are wrong" separately from "we could not read it".
- **Parsers may not guess.** Unknown lines and currencies raise `ParseError`.
- **Error messages never echo extracted text.** `parse_de_decimal` and `parse_de_date` say "Not a
  German number" / "Not a German date" / "Invalid date", not the value, so a message that reaches
  a log, the API or an agent carries no PDF content. A caller that knows the field may name it.

## Invariants and gotchas
- `Event` is frozen and `extra="forbid"`. Unknown fields are errors, not ignored.
- `isin` must match `^[A-Z]{2}[A-Z0-9]{9}[0-9]$`. `currency` must be three capitals.
- `qty` must be > 0. All amounts except `realized_gain_ing` must be ≥ 0.
- Compare `Decimal`s by value. `Decimal("2.00") == Decimal("2")`, but `str()` differs. The tests
  check `str()` where the printed precision matters.
- `ChecksumError.checks` holds all checks, passing and failing. The UI shows both.
- The gross tolerance depends on the price's printed exponent. A price printed with fewer digits
  gets a larger tolerance. Do not widen it globally to fix one case.
- `checks.py` imports `errors.py`. `errors.py` imports `Check` only under `TYPE_CHECKING`, which
  avoids a cycle.

## How to extend
- **Add a field to `Event`:** add it in field order (it becomes a CSV column), give it a default
  if old parsers do not set it, add a tests case, then run `just types` to regenerate the TS types
  and update the fixtures and parser tests that build the event.
- **Add a check for dividends:** implement the rule in `checks.py`, return it from
  `trade_checks` for `EventType.DIVIDEND`, and add a test with a dividend event that has known
  amounts. Do not reuse the buy/sell formulas.
- **Add a new error type:** subclass the closest existing error and add a handler in
  `api/app.py` that maps it to an `ApiError.kind`.

## Known gaps
- No church tax (Kirchensteuer) or other fee columns. Add them when the user supplies a PDF
  with those lines. Until then, the parser fails on those lines.
- No dividend checks. `trade_checks` returns `[]` for dividends.
- `realized_gain_ing` is not checked. It is compared to our own FIFO later.
- Foreign-currency trades are not modelled. `currency` is stored, but no FX check exists.
