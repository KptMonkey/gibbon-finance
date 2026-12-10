# tests

## Purpose
`tests/` checks the arithmetic (`core`), the parsers (on invented text fixtures), and the API
(with a faked PDF reader). It also holds the invented fixtures and the fixture tool's input rules.

It is not responsible for real personal data. Real PDFs are only used by one smoke test, and that
test runs only on request (`just test-real`) and skips when `data/` is absent.

## Interface
- `tests/fixtures/ing/*.txt`: pdfplumber-style text with invented identities and amounts (ISINs, order numbers, dates, quantities, prices, taxes), one file per layout. The layout is that of a real ING document; the values are not. Read by the parser tests.
- `tools/make_fixture.py` (run with `just fixture PDF NAME`): turns a PDF into a fixture. Documented here, not in `tools/`.
- `tools/survey_formats.py` (run with `just survey DIR`): reports how many distinct layouts a
  folder of PDFs holds, so a plan knows which fixtures are missing. It parses no values and
  prints no document content. Documented here, not in `tools/`.
- `tests/builders.py`: `ISIN`, `d(value)` and `make_buy(...)`, shared by the ledger, analytics and
  market tests. A test file imports them with `from builders import ...` (pytest puts `tests/` on
  the path). Builders with a different shape stay in their own test file.
- `tests/test_numbers.py`, `tests/test_checks.py`: unit tests for `core`.
- `tests/test_ing_verkauf.py`, `tests/test_ing_kauf.py`, `tests/test_costs.py`: parser tests on
  text fixtures, including synthetic variants (tampered net, foreign currency, missing time).
- `tests/test_ing_depotauszug.py`: statement parser tests, including a cut-off statement, a wrong
  `Anzahl Posten`, and a removed position with the total adjusted to match.
- `tests/test_ing_real_pdfs.py`: smoke test on real PDFs in `data/raw/ing/`, trades and statements. Marked `real_data`: only `just test-real` runs it.
- `tests/test_api.py`: API tests with `gibbon_finance.modules.ing.pdf.extract_text` replaced. For
  `/api/import`: an empty folder, an import with a fetch, demo mode, a failed file, a broken and
  a conflicting store, and the write guard. The price fetch is replaced in each.
- `tests/test_refresh.py`: the Import button's steps with a fake fetch: the order, when the fetch
  is skipped, that demo mode leaves a copy of the demo byte-identical, a securities error, and
  the child process (its command and every way its output can fail) with `subprocess.run`
  replaced.
- `tests/test_store.py`, `tests/test_importer.py`: the CSV store (read checks) and the importer.
- `tests/test_ledger_*.py`: the ledger (FIFO cases A–P, adjustments, cash flows, reconcile checks).
- `tests/test_reconcile_cli.py`: the reconcile command, its verdict and exit codes `0`–`3`. It
  includes the interaction test where the printed `missing_cost` is followed and the gain then
  matches exactly. Statements are faked by replacing `gibbon_finance.inputs.ing.parse_statement`.
- `tests/test_analytics_portfolio.py`: the portfolio figures, hand-computed cases A–H (value point,
  holding gain, weights, top-n with Other, realised, uncovered, empty, incomplete statement), plus
  I (quantity mismatch) and J (uncovered sell) for unknown costs.
- `tests/test_analytics_market.py`: market value (price, statement fallback, non-EUR, new
  position), the split by attribute, and estimated dividends (ex-date, split factor, USD), all
  hand-computed. It also covers `dividend_flows` and `isins_without_dividend_data` (a sold ISIN
  with no map row, a renamed one, an opening lot), and `lot_dividends` (the holding window, a
  split between two ex-dates, a rename with a ratio, another currency, no data, and all lots of
  a history adding up to `dividend_flows`).
- `tests/test_analytics_performance.py`: `xirr` (X1–X7: one year, two buys, a leap year, a loss, no
  positive or no negative flow, one flow, none) and `performance`: the Modified Dietz cases T1–T4
  (two periods with a dividend, a mid-period buy, a sell, an untrusted point), year rows Y1,
  position XIRR P1 (two years, under a year, a renamed ISIN), D1 (no dividend data) and U1 (an
  uncovered sell). Every expected value is written out by hand in the test.
- `tests/test_analytics_trades.py`: realised trades (two lots, held under a year, an uncovered
  sell, the verified flag), open positions with two lots, and `rank` (sizes 1/0, 3/3, 5/5, ties,
  unranked rows). With dividends: one year exactly, two lots partly sold, another ranking order,
  no data, and an uncovered sell.
- `tests/test_analytics_benchmark.py`: the simulation, B1–B6 (one buy, two buys, a clamped sell, a
  dividend on the units held before the ex-date, a Saturday and a young ticker, `not_eur` /
  `no_prices` / `ends_early`), and the comparison, C1–C6 (a hand-solved XIRR of two buys, under
  a year, the user's XIRR echoed from `Performance`, the with-dividends variant, an unavailable
  benchmark kept in the list, the series dates). Every expected value is written out by hand.
- `tests/test_goals_config.py`: `read_goal` and `write_goal` on `tmp_path` files: a full file, a
  minimal one (defaults), a missing file, bad JSON, the version, an unknown key, each limit
  (target, years, rate, monthly, inflation, date, picture names and their number), a round trip
  and a refused write. The error text names the key and not the value.
- `tests/test_goals_images.py`: each picture type by its first bytes, refused content and size, a
  type that does not match, no path outside the folder, and that pruning keeps listed and
  unrelated files.
- `tests/test_analytics_goal.py`: the projection, P1-P10 (a typed rate, a monthly contribution,
  contribution after growth, the reach month, inflation, the compound average, the band with an
  odd and an even count, a typed rate inside the band, few years, the target date, `add_months`
  and the horizon), and the progress: which picture a value shows with 1, 3, 4 and 11 pictures,
  exactly on and just below a threshold, a negative value and no pictures. Every expected value is
  written out by hand.
- `tests/test_strategies_config.py`: each rule of `strategies.json`, a round trip, a missing and a
  broken file, a failed write, and the member rules (mapped, ETF, ISIN unchanged).
- `tests/test_analytics_scope.py`: which ISINs each scope holds, renames included.
- `tests/test_exposure_config.py`: each rule of `exposure.json`, a round trip, a missing and a
  broken file, a refused write, and that no value is quoted in an error.
- `tests/test_analytics_exposure.py`: the look-through by hand (two funds, no data of one kind, a
  share called "Other", folding with a gap kept, no data at all, no value).
- `tests/test_analytics_strategy.py`: status, buy and sell plans and the cash needed, by hand
  (an underweight as the binding case, the band edge, an unavailable strategy, the FIFO gain).
- `tests/test_dashboard.py` also covers strategies and scopes: the depot scope equals the
  dashboard, a scope's own history and scaled contribution, a broken strategy leaving the rest
  intact, the editor's candidates and a refused save.
- `tests/test_dashboard.py`: `dashboard.load` on small folders built in `tmp_path`, and on the demo set
  (with its price cache, and copied without it to prove the statement view is unchanged). It also
  covers `comparison`: two available benchmarks, no `benchmarks.csv`, a broken one; and `goal` and
  `projection`: on the demo, without a goal, a broken `goal.json`, a leftover old goal file, and
  `save_goal` (an unknown picture is refused, unlisted pictures are pruned).
- `tests/test_api.py` also covers `/api/dashboard`: cent rounding (including every `*_pct` and
  `*_pp` in `performance`, `trades`, `comparison`, `goal` and `projection`), the empty folder, `data_error`.
  It also covers the strategies, scope and plan endpoints: a round trip in a copy of the demo, each
  error kind, the write guard (`Content-Type`, `Origin`) and that a bad request is not echoed.
  The same for the exposure endpoints, and the demo strategies' exposure. For the goal: the
  editor round trip, refused bodies, and the picture upload and serving (type, size, with and
  without a length, the write guard, no path outside the folder).
- `tests/test_inputs.py`: `load_statements` (PDF and JSON, sorting, duplicate ids, per-file cache).
- `tests/test_i18n_sectors.py`: reads `web/src/lib/i18n/en.ts` and `de.ts` and checks that each
  has a name for exactly the sectors of `exposure.config.SECTORS`.
- `tests/test_market_securities.py`, `test_market_benchmarks.py`, `test_market_cache.py`,
  `test_market_fetch.py`: the securities map and its template command, the benchmark list, the
  price and dividend cache, and the fetch command with a fake fetcher (no network). They check
  that only `(ticker, start, end)` reaches the fetcher (benchmark tickers included, a shared
  ticker once), that a failed ticker keeps its old file, and the `--json` lines.
- `tests/fixtures/demo/`: a synthetic data set in the real folder layout (`events.csv`,
  `adjustments.csv`, `securities.csv`, `benchmarks.csv`, `goal.json`, `goal-images/`, `strategies.json`, `exposure.json`, `market/` (a synthetic price and dividend
  cache, with two EUR benchmark tickers),
  `raw/ing/auszug/*.json`). Made by `tools/make_demo_data.py` (`just demo-data`),
  committed, and shown by `just dev-demo`. `tests/test_demo_data.py` checks that it reconciles
  (`verdict == "passed"`), has both a gain and a loss, that the benchmark files are EUR and start
  on or before the first flow, that the goal shows the picture of the demo value and the
  returns hold two full years, that one demo strategy is out of its band and one is not, and that
  generating the set twice gives identical bytes. The two ETFs of the strategies have their own
  random generators, so adding them left the other trades unchanged.

## How it works
1. `just fixture PDF NAME` reads the PDF with `gibbon_finance.modules.ing.pdf.extract_text`.
2. The tool reads `data/redact.txt`, which the user filled in. It refuses to run while any
   `<…>` placeholder line is left. It prints only the line numbers.
3. It replaces each listed string (longest first, case-insensitive) with `REDACTED`.
4. It replaces IBANs with the placeholder `DE00 0000 0000 0000 0000 00`, and the routing line (a
   line of `T_` and an id, same on every page) with `T_REDACTED`. Both go by pattern, so neither
   needs a `redact.txt` entry.
5. It scans the result again. If a listed string or a non-placeholder IBAN is still there, it
   exits 1 and writes nothing. It prints only the count.
6. Otherwise it writes the fixture and prints `wrote OUT (N lines)`.
7. Parser tests read the fixture text and assert the parsed values.

`just survey DIR` is the step before a parser is written:
1. It extracts each PDF's text and reduces it to a fingerprint: the document title, the set of
   labels from its own whitelist, and the labels between `Kurswert` and `Endbetrag`.
2. It groups the files by fingerprint and prints one example file name per group, and one per
   quantity-decimals bucket inside a group, because a fractional quantity is its own parse case.
3. An unrecognised line is only printed when it carries an amount, and only as a stem: the line
   is redacted through `data/redact.txt` first, then cut to four letter-only words. Anything
   after the first footer label is counted, never printed, because the address block lives there.

## Decisions and reasons
- **Fixtures are text, not PDFs.** Text is editable, diffable, and small. Tests run in any clone.
  Committed PDFs would carry the whole layout and metadata, which is harder to scrub.
- **Real PDFs are only used in one smoke test.** It checks the count and the type of the parsed
  events, not the values. A failure shows no raw content: not even an event id, only field names.
  It skips when `data/raw/ing/` has no matching PDFs, so a fresh clone still passes.
- **The real-PDF test is opt-in.** It has the pytest marker `real_data`, and `addopts` in
  `pyproject.toml` deselects that marker. So `just test` and `just check` (what agents run) never
  open `data/`. The user runs `just test-real`; its own `-m real_data` overrides the default.
- **The smoke test widened to every PDF under `data/raw/ing/`, recursively, in iteration 2.**
  Iteration 1 narrowed it to two sample Verkauf PDFs because Kauf and most Verkauf layouts were
  not parsed yet. Iteration 2 closes that gap, so the exit criterion — every real document
  parses — belongs in the suite. It asserts counts, types and unique `event_id`s only, never
  values, so a failure still shows no content.
- **The fixture tool uses the user's strings, not guessed patterns.** Guessing address positions
  is fragile. The user lists each personal string once.
- **The tool refuses to write on a leftover.** It cannot catch a string the user did not list.
  The user should skim each fixture once before committing it.
- **The IBAN regex is broader than the IBAN format.** It also matches grouped strings, so a stray
  match is replaced rather than leaked. The cost is a placeholder where a number happened to match.
- **The survey redacts before it truncates.** Truncating first cut a multi-word personal string
  into a part that no longer matched `redact.txt`, and the part was printed. Order matters.
- **The survey prints a stem only for lines that carry an amount.** Those are the lines a parser
  must understand. Address and footer lines carry no amount, so they never need printing.
- **Synthetic variants are made in the test, by string edits.** For example, the tampered JD test
  replaces `874,11` with `874,21` in the fixture text. No new hand-written fixture files are added.

## Invariants and gotchas
- **No test goes online.** `just dev` installs the Yahoo library into the same environment, so a
  test of the import must replace `gibbon_finance.refresh._run_fetch` (or `subprocess.run`) or use demo
  mode.
- **The demo set is made up.** Its realised gains and statement quantities come from our own
  `build_ledger`, so it proves nothing about correctness. It feeds the UI and offline tests only.
  Regenerate it with `just demo-data` after changing the generator, and commit the result.
- **Agents never read `data/` or print raw extracted text.** Whatever an agent reads goes to a
  model API. Use `tests/fixtures/` only. Check counts and exit codes, not contents.
- `data/redact.txt` is never committed. `data/` is gitignored.
- Fixtures contain no real trade data: order numbers, ISINs, amounts and dates are invented, and
  there is no name, address, IBAN or depot number. Keep it that way: a fixture made from a real
  PDF must have every value replaced before it is committed.
- The fixture is the pdfplumber output, so its line breaks and spacing follow pdfplumber, not the
  PDF layout. Parser regexes must match the fixture text.
- Page 2 of a Verkauf holds extra tax lines (loss pots, QuSt). The parser must ignore them, except
  for the `Veräußerungsgewinn` line.
- Every trade fixture prints `um HH:MM:SS Uhr` in its date line. The parsers require it, so
  a synthetic variant that removes it must fail.
- A savings-plan buy is titled `Wertpapierabrechnung Kauf aus Sparplan`. The document-type
  regex matches `Kauf` inside that title, so the variant is not visible in the detected type.
- A fractional residual sell is a second document with its own order number (`…099` next to the
  main order `…098`), so one logical trade can produce two events.

## How to extend
- **Add a fixture for a new PDF type:** the user adds the strings to `data/redact.txt` → run
  `just fixture PDF NAME` → replace every identity and amount in the output with invented values
  (ISIN, WKN, order number, dates, quantities, prices, taxes, tax-pot balances, document id), and
  keep every sum consistent → write the parser test with the expected values. The tool's output
  alone is not safe to commit: redaction removes the strings you list, not the trade itself.
- **Add a synthetic case:** copy the fixture text inside the test, change one value with a string
  edit, and assert the error. Do not add a new fixture file for a tampered copy.
- **Add a real-PDF case:** widen the ISIN filter in `test_ing_real_pdfs.py`. Keep the assertions to
  counts and types.

## Known gaps
- Fixtures, one per known layout:
  | Fixture | Layout |
  |---|---|
  | `verkauf_kapst.txt`, `verkauf_quellensteuer.txt` | Verkauf, `Provision`, with and without tax lines |
  | `verkauf_courtage.txt` | Verkauf, `Courtage` + `Handelsplatzgebühr` + `Provision` |
  | `verkauf_zwischensumme.txt` | Verkauf, `Zwischensumme`, fractional residual |
  | `kauf_whole.txt` | Kauf, `Provision`, whole quantity |
  | `kauf_sparplan_fractional.txt` | Kauf aus Sparplan, `Zwischensumme`, fractional |
  | `kauf_provision_fractional.txt` | Kauf aus Sparplan, `Provision`, fractional |
  | `kauf_zwischensumme.txt` | Kauf, `Zwischensumme`, whole quantity |
  | `depotauszug_1.txt` to `depotauszug_4.txt` | Depotauszug, two pages with `Übertrag`; `_4` has a position priced in a foreign currency |
- `verkauf_courtage.txt` is the loss fixture (`Veräußerungsverlust`). Kirchensteuer has no fixture.
- Foreign-currency trades have no fixture. Every sampled trade PDF is in EUR, and the parsers
  refuse anything else (tested by editing `EUR` in a buy and a sell).
- No fixture-tool test. The tool is checked by running it on the real samples only.
- The IBAN regex is not tested against every IBAN format.
