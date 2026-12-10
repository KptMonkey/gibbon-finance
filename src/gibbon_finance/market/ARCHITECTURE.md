# market

## Purpose
`market` holds what the PDFs do not: which ticker, sector, region, class and currency each ISIN
has (the securities map), and the daily closes and dividends fetched for those tickers (the
cache). It also holds the one command that uses the network.

It does not compute anything from the data. Valuing a position and estimating dividends are pure
functions in `analytics`. It does not decide whether a price is right; a wrong ticker shows up
because the dashboard prints the market value next to the statement value.

## Interface
- `securities.py`
  - `Security(isin, ticker, sector, region, asset_class, currency, note)`: every field but `isin`
    may be `None`.
  - `read_securities(path) -> dict[str, Security]`, `write_securities(path, rows)`,
    `add_missing(existing, wanted) -> list[Security]`, `SecuritiesError`.
  - `add_open_positions(securities_path, events_path, adjustments_path) -> (added, kept,
    without_ticker)`: adds a blank row for every open ISIN that has none and writes only when
    something is added. Raises `SecuritiesError`, `StoreError`, `AdjustmentsError`, `LedgerError`
    or `ChecksumError`. Called by the command below and by `gibbon_finance.refresh`.
  - `python -m gibbon_finance.market.securities SECURITIES EVENTS ADJUSTMENTS` (`just securities-template`):
    the same, with the name in `note`. Prints counts.
- `benchmarks.py`
  - `Benchmark(ticker, label)`, `read_benchmarks(path) -> list[Benchmark]` in file order,
    `BenchmarksError`. The file is `data/benchmarks.csv`, header `ticker,label`, at most 4 rows,
    no duplicate ticker, label 1–40 characters. A missing file is `[]`.
- `cache.py`
  - `PricePoint(date, close, currency)`, `DividendPoint(ex_date, amount, currency)`,
    `TickerData(prices, dividends)`, `CacheError`, `FetchError`.
  - `read_prices(cache_dir, ticker)`, `read_dividends(cache_dir, ticker)`: `[]` for a missing file.
  - `has_dividends(cache_dir, ticker)`: whether the dividend file exists. An empty file means the
    ticker was fetched and paid nothing; a missing one means it was never fetched.
  - `write_ticker(cache_dir, ticker, data)`: replaces both files of a ticker.
- `fetch.py`
  - `run(securities_path, events_path, cache_dir, fetcher, today=None, benchmarks_path=None,
    adjustments_path=None) -> FetchReport(ok, skipped_without_ticker, failed)` and the `Fetcher` type
    `(ticker, start, end) -> TickerData`.
  - `python -m gibbon_finance.market.fetch SECURITIES EVENTS ADJUSTMENTS BENCHMARKS CACHE_DIR [--verbose]
    [--json]`. Exit `0` all fetched, `1` at least one ticker failed, `2` bad input
    (a broken securities, adjustments or benchmarks file included). Two callers:
    `just fetch-market` (the user, in a terminal) and `gibbon_finance.refresh` (the Import button), which
    starts it as a child process with `--json`.
  - `--json` changes only what is printed: one line on stdout, `{"ok", "failed": [[ticker,
    reason]], "skipped_without_ticker"}`, or `{"error": "…"}` for every exit `2` the command
    handles. The library may print lines before it, so a reader takes the last non-empty line.
- `yahoo.py`: `fetch_ticker(ticker, start, end) -> TickerData`, `ensure_installed()`. The only
  file that imports the Yahoo library.

## How it works
1. The user runs `just securities-template`, or presses Import. It reads `data/securities.csv` (missing is empty),
   builds the ledger from `events.csv` and `adjustments.csv`, and appends a row for each open
   ISIN not yet in the file. Existing rows are written back unchanged. The user fills in the rest.
   The user also types `data/benchmarks.csv` (`ticker,label`) by hand: the tickers the
   dashboard simulates their cash flows into. Nothing writes that file.
2. The user runs `just fetch-market`, or presses Import. `run` reads the first cash-flow date (the earliest event, or an
   earlier opening lot), the map and the benchmark list. It fetches each distinct ticker of both (a ticker in both once) from that date
   to tomorrow (the end is exclusive), with a pause of one second between tickers. Benchmark
   tickers are sent like the holding tickers: the ticker and the dates, nothing else.
3. For each ticker `fetcher(ticker, start, end)` returns `TickerData`. `run` writes
   `prices/<ticker>.csv` and `dividends/<ticker>.csv`: both go to temp files first, then both are renamed, so a write failure
   leaves the old pair untouched.
4. If a ticker raises or returns no prices, the old files stay and the run goes on. The command
   prints `tickers: N ok, N failed; skipped: N without ticker`. `--verbose` names the failed
   tickers and the exception class, never the message.
5. `gibbon_finance.dashboard.load` reads the cache with `read_prices` and `read_dividends` on each request.
   The API server process never fetches itself. Without any cached price the dashboard shows the
   statement view.

## Decisions and reasons
- **The network lives in one explicit command.** `yahoo.py` imports the library inside the
  function, and the library is an optional extra (`uv run --extra market`). A normal `uv sync`
  has no network code; `just dev` installs it for the Import button. `just privacy-check` fails if
  the library is named outside `yahoo.py`, or if code outside `market/` imports `yahoo` or `fetch`
  or names them, except for the one module-name string in `refresh.py`.
- **The Import button starts the command as a child process** (user, 2026-12-08). The API process
  never imports network code, and nothing goes online until the button is pressed. Rejected:
  importing `fetch` into the API.
- **Only `(ticker, start, end)` leaves the machine.** Never an ISIN, a name, a quantity or an
  amount. Yahoo still sees the ticker list from the user's IP; the user accepted that.
- **`fetch` takes the fetcher as an argument.** Tests pass a fake one, so they need no network
  and can assert exactly what would be sent.
- **The user types the tickers.** An automatic ISIN-to-ticker match could pick a wrong listing
  and give a wrong price without any sign. The template only saves typing.
- **The map is gitignored (`data/securities.csv`).** It lists holdings. A synthetic copy sits in
  `tests/fixtures/demo/`.
- **The start covers opening lots.** Opening lots are hand-entered and can be dated before the
  first imported event. The benchmark simulation puts a flow on each of them, so the fetch starts
  at the earlier of the two. Otherwise every benchmark would be `starts_late`.
- **Prices keep their currency and are never converted.** A non-EUR row is stored as is; the
  analytics treat it as unusable. There is no FX in this iteration.
- **`Close`, not `Adj Close`.** The spike showed `Close` is split-adjusted and dividends are
  split-adjusted too. `Adj Close` also removes dividends, which would count them twice.
- **Floats are rounded on the way in.** Closes to 4 places, dividends to 6, because Yahoo's
  floats carry binary noise. The cache holds Decimal strings. A value that rounds to zero is
  dropped, because the reader rejects it and one such row would fail every dashboard request.
- **An empty answer is a failure.** Yahoo returns no rows for a wrong ticker and raises nothing.
  An empty dividend list is fine (an accumulating ETF pays none); an empty price list is not.
- **Whole-file replace, no merge.** Each run fetches from the first cash-flow date, so the new file
  is complete. A merge would keep stale values.

## Invariants and gotchas
- Nothing here is imported by `core`, `ledger` or `analytics`. `api` may import `cache`,
  `securities` and `benchmarks` (for their errors) only. `refresh.py` imports `securities`.
- Agents never make a real fetch: tests pass a fake fetcher or replace `refresh._run_fetch`.
- The word for the Yahoo library may appear in `yahoo.py` only (`privacy-check` greps for it).
- `FetchError` lives in `cache.py`, not `fetch.py`. `python -m gibbon_finance.market.fetch` runs `fetch.py`
  as `__main__`; `yahoo.py` importing it from there would load a second copy and a second class,
  and `except FetchError` would miss it. A test runs the real `python -m` entry point.
- A ticker is checked against `[A-Za-z0-9^][A-Za-z0-9.=^-]{0,19}` when read, because it goes into
  a request and into a file name.
- Reading a broken map or cache raises with the line and field, never the value. A row with too
  few cells is an error too, not a crash.
- Yahoo's index is in the exchange's time zone; `yahoo.py` takes the local date, which is the
  trading day.
- Yahoo is an unofficial scraper and can break or rate-limit. A real HTTP 429 was not seen in the
  spike. The result is a failed ticker and a stale cache, never a changed number.
- **A CSV that is not UTF-8 gives a named error, not a traceback.** Every reader (`securities.csv`,
  `benchmarks.csv`, the cache files) turns a `UnicodeDecodeError` into its own error,
  `"<file name>: not UTF-8 text"`, without the bytes (copy of `core/jsonfile.py`). The two hand-kept
  files, `securities.csv` and `benchmarks.csv`, are read as `utf-8-sig`: Excel saves with a byte
  order mark, and without it the header would not match. The cache files are ours and plain UTF-8.
- **A file that cannot be read or parsed as CSV gives a named error too.** `benchmarks.csv` and
  the cache files turn an `OSError` (a folder in the file's place) into `"<file name>: cannot be
  read"` and a `csv.Error` (a field over the 131 072 character limit) into `"<file name>: not valid
  CSV"`, so a broken benchmark reaches `benchmark_error` and not a 500.

## How to extend
- **A new source** (another bank's prices, a CSV): write another function with the `Fetcher`
  signature and pass it to `run`. Nothing else changes.
- **A new map column:** add it to `COLUMNS` and `Security`. Old files fail the header check on
  purpose; add the column by hand.
- **FX:** add a rates file to the cache and convert in `analytics`, not here.

## Known gaps
- No FX. A USD price or dividend is unusable and the position falls back to its statement value.
  A benchmark must be quoted in EUR too; a benchmark in another currency is unavailable.
- Dividends are market data, so a pre-ex-date holding is estimated from the ledger. They are not
  the amounts actually paid.
- Only the daily close is kept. No intraday price, no history for positions without a ticker.
- The real Yahoo adapter is checked by hand on public tickers, not by the test suite.
