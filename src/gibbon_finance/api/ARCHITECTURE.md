# api

## Purpose
A FastAPI app that exposes the module code to the web UI on localhost: it reads the data folder
for the dashboard, saves the config files, and runs the import. It returns JSON. Errors come back
in one shape.

It is a thin adapter. It holds no finance logic and no parsing rules. A CLI would call the same
module code the same way.

It is not responsible for PDF uploads (there are none: the user copies the files into the data
folder), network access, auth, or serving the web files. The frontend is served by Vite in dev and
is a separate module (`web/`).

## Interface
- `GET /api/health` → `200 {"ok": true}`.
- `POST /api/import` (JSON `{}`) → `200 ImportResponse`. Calls `gibbon_finance.refresh.refresh` on the
  data folder: import the PDFs under `raw/`, add blank `securities.csv` rows, fetch prices.
  Fields: `files`, `parsed`, `failed`, `added`, `unchanged`, `failures` (`file`, `error`,
  `message`), `securities_added`, `securities_without_ticker` (`null` when that step did not run
  or failed), `securities_error`, `prices_status` (`fetched`, also when some tickers failed;
  `import_failed`, `no_events`, `disabled`, `error`), `prices_ok`, `prices_failed` (tickers only)
  and `prices_error`. A partial failure is a report, not an HTTP error. A broken or conflicting
  store: `500` `data_error`. `403` `forbidden` by the write guard.
  With `GIBBON_FINANCE_DEMO=1` (read on each request; set by `just dev-demo`) only the import runs.
- `GET /api/dashboard` → `200 DashboardResponse`: `empty`, `summary` (the current value),
  `history` (value and cost per statement, plus one point from the cached prices), `holdings`
  (each with `value_source` `price` or `statement`, `value_date` and `statement_value`),
  `distribution` (`position`, `sector`, `region`, `asset_class`, `currency`), `dividends`
  (`null` without cached dividends: a gross EUR `total`, `per_year`, `not_converted_count`), and
  `health` (reconcile counts and `verdict`). `summary` also says how many positions were valued at
  a price (`positions_priced`), how many have no value (`positions_unvalued`), the `price_date`
  (the **oldest** price used) and `prices_stale` (that date is over 7 days old). `as_of` is the
  later of the newest value date and the last trade, so a trade is never dated before itself.
  `performance` (`null` without cash flows or valuation points) has `with_dividends` (`null`
  without cached dividends) and `without_dividends`, each `Returns`: `xirr_pct`, `twr_pct`,
  `twr_pa_pct`, `per_year` and `per_position`; plus the two `dividend_effect_*_pp` fields and
  the counts `periods`, `longest_period_days`, `dividends_missing_isins` and
  `dividends_uncertain_count`. `trades` has `realised` and `open`, each `Rankings` with
  `absolute`, `pct` and `annualised` `Ranking`s (`best`, `worst` worst first, `unranked`), plus
  `realised_count` and `excluded_uncovered`. `realised_with_dividends` and
  `open_with_dividends` are the same rows ranked with dividends (`null` when no row has a
  dividend figure), and `realised_without_dividend_data` and `open_without_dividend_data` count
  the rows whose `dividends` is `null`. Each row also has `dividends`, `gain_with_dividends`,
  `gain_pct_with_dividends` and `annualised_pct_with_dividends`. `comparison` (`null` without a `performance` or a
  `benchmarks.csv` row) has `as_of`, `start`, `mine_value`, `mine_series` and one entry per
  `benchmarks` row: `ticker`, `label`, `unavailable` (`null`, or `no_prices`, `not_eur`,
  `starts_late`, `ends_early`, `has_gap`, and then no figures), `final_value`, `clamped_sells`, `withdrawal_shortfall`, a `series`
  on the dates of `mine_series`, and `with_dividends` (`null` without usable benchmark dividend
  data) and `without_dividends`, each a `BenchmarkVariant`: `xirr_pct`, `mine_xirr_pct`,
  `xirr_diff_pp`, `total`, `mine_total`, `total_diff` (the user minus the benchmark, plus `withdrawal_shortfall`). All
  percentages are rounded to 0.01 here and are before tax; an unknown figure is `null`.
  `goal` (`null` without `goal.json`) has `target`, `target_date`, `progress_pct` (not capped),
  `reached`, `image_count`, `image_index` (0-based) and `image` (the file name), both `null`
  without pictures, and `next_image_amount` (`null` when there is no next picture).
  `projection` (`null` without `goal.json`) has `as_of`, `start_value`, `unavailable`
  (`null` or `few_years`, and then no `scenarios`), `rate_source` (`typed` or `years`),
  `years_used`, `lower_years`, `upper_years`, `monthly`, `horizon_years`, `inflation_pct`,
  `target`, `target_date`, `target_date_passed` and three `scenarios` (`pessimistic`, `base`,
  `optimistic`): `rate_pct`, `held_at_base`, yearly `points` (`date`, `value`, `real_value`), `reach_date`,
  `value_at_target`, `on_time`, and the `_real` twins of the three (today's money, `null`
  without an inflation rate). `goal_error` is `null`, or why `goal.json` could not be used (the
  file, then key names, never values), or that a leftover `goal.toml` is no longer read; `goal` and `projection`
  are then `null` and the rest is unaffected.
  `benchmark_error` is `null`, or why the comparison is missing: `benchmarks.csv` or the cache file
  of a benchmark is invalid (file, line and field, never a value); `comparison` is then `null` and
  the rest is unaffected. A broken cache file of a *holding* is still a `data_error`.
  `dividends` also has `uncertain_count`. `summary.cost`, `summary.gain`, `summary.gain_pct`, `history[].cost` and `summary.realised` are
  `null` when the ledger cannot give a trustworthy figure (see `analytics/ARCHITECTURE.md`).
  `performance.twr_index` is one `(date, with_dividends, without_dividends)` per valuation point,
  starting at 100. `holdings[].strategy_id` names the strategy of a member, `distribution.strategy`
  has a strategy as one row. `strategies` has per strategy `id`, `name`, `band_pp`,
  `market_value`, `weight_pct`, `cost`, `gain`, `gain_pct`, `unavailable` (`null`, `no_value`,
  `empty`), `needs_rebalancing`, `to_band`, `exact` (what buying alone needs) and `members`
  (`isin`, `name`, `value`, `target_pct`, `actual_pct`, `deviation_pp`, `outside_band`), and
  `countries` and `sectors`, each an `ExposureView`: `slices` (rows as in `distribution`),
  `oldest_as_of`, `covered_pct`, `missing_count`. `exposure_error` is `null`, or why
  `exposure.json` is not used (every holding then has no data).
  `strategies_error` is `null`, or why the file or one strategy is left out. `scopes` has `id`,
  `kind`, `label` and `unclassified_count`.
  Every row of `distribution` and of an `ExposureView` has `label`, `value`, `weight_pct`,
  `kind` (`item`, `unclassified`, `other`, `no_data`) and `count` (the rows an `Other (n)` holds,
  else `null`). The UI translates by `kind` and never reads those labels.
  Reads the folder `GIBBON_FINANCE_DATA_DIR` (default `data`) on each request, including
  `securities.csv`, `benchmarks.csv`, `goal.json` and `market/`. **The server process only reads the cache. It never imports
  `market.yahoo` or `market.fetch`** (`just privacy-check` enforces it); `/api/import` runs the
  fetch as a separate process. Without cached
  prices the answer is the statement view; the strategies' members still use what is held today
  (`valued_from` is the oldest value among them). A broken data file gives `500` `data_error`.
- `GET /api/scope/{scope_id}` → `ScopeResponse`: `scope`, `history`, `performance`,
  `comparison`, `projection`, `share_pct`, `goal_error`, `benchmark_error`: the dashboard's figures on the scope's
  positions. `depot` equals the dashboard's. Without cached prices a scope can end on a newer
  statement than the depot, when only a position outside it lacks a value; `share_pct` still
  compares both at the depot's date. Unknown id: `404` `not_found`.
- `GET /api/strategies` → `StrategiesResponse`: `strategies` (as in the file), `candidates`
  (`isin`, `name`, `held`, `member_of`, `problem`: ETFs held now, and every current member) and
  `problems`. `problem` is a code (`no_securities_row`, `not_etf`, `isin_changed`) or `null`;
  `problems` are English sentences. `health.reason` in the dashboard is a code too (`no_events`,
  `no_statements`, `no_positions_compared`, `no_ing_figure`) or `null`. A file that cannot be read: `422` `invalid_config`.
- `PUT /api/strategies` (JSON `{"strategies": [...]}`) → the new `StrategiesResponse`. Checks
  everything, then replaces `data/strategies.json`. `422` `invalid_config` for a bad body or
  member, `403` `forbidden` by the write guard.
- `GET /api/strategy/{id}/plan?mode=buy|sell&amount=&target=band|exact` → `PlanResponse`:
  `unavailable`, `amount`, `trades` (`isin`, `name`, `side`, `amount`, `after_pct`,
  `realised_gain`), `cash_in`, `cash_out`. Without `amount`, `buy` invests what `target` needs
  and `sell` adds nothing. `amount` is 0 to 10^12.
- `GET /api/exposure` → `ExposureResponse`: `funds` (as in the file), `candidates` (`isin`,
  `name`, `held`: ETFs held now, and every ETF with data) and `sector_names`. A file that cannot
  be read: `422` `invalid_config`.
- `PUT /api/exposure` (JSON `{"funds": [...]}`) → the new `ExposureResponse`. Checks everything,
  then replaces `data/exposure.json`. Same errors and write guard as the strategies.
- `GET /api/goal` → `GoalResponse`: `goal` is `null` without a file, else `GoalSettings`:
  `target`, `target_date`, `rate_pct`, `monthly`, `years`, `inflation_pct`, `images`. A file that
  cannot be read: `422` `invalid_config`.
- `PUT /api/goal` (JSON `GoalSettings`) → the `GoalResponse` of the goal this request saved (not
  read back, so a parallel save cannot change the answer). Checks everything, also that
  every listed picture was uploaded, replaces `data/goal.json`, then deletes the pictures the old goal listed and this one does
  not, and unlisted ones older than a day (a fresh unlisted one is another tab's upload). Saves run one
  at a time. Same errors and write guard as the strategies.
- `POST /api/goal/images` (the picture as the raw body; `Content-Type` `image/png`, `image/jpeg`
  or `image/webp`) → `GoalImageUploaded` `{name}`. The file is written at once. `400`
  `invalid_file` over 5 MB or for content that is not of that type (the browser takes the type
  from the file extension, so the message says the two must agree), `403` `forbidden` by the
  write guard.
- `GET /api/goal/images/{name}` → the picture, with the media type of its extension and
  `X-Content-Type-Options: nosniff`. `404` for a name that is not a picture name, or has no file.
- **The API writes `data/strategies.json`, `data/exposure.json`, `data/goal.json`, files in
  `data/goal-images/` and, through `/api/import` only, `data/events.csv`, `data/securities.csv`
  and `data/market/` (written by the fetch process). Nothing else.**
- `models.py`: `ImportResponse`, `ImportFailure`, `ApiError`, `DashboardResponse` and its parts.
  The web types are generated from these.
- `schema.py` (step 7): `python -m gibbon_finance.api.schema PATH` writes the JSON Schema for the TS types.
- `app.py`: `app` (the FastAPI instance), `error_response` (builds an `ApiError` response).

`dashboard.py` (top level, `gibbon_finance.dashboard.load`) does the reading and the maths; `app.py` only
maps its result to the models and rounds.

Called by: the browser (through the Vite proxy `/api` → `127.0.0.1:8000`), and `tests/test_api.py`.

## How it works
1. `POST /api/import` takes a module-level lock and calls `gibbon_finance.refresh.refresh(data_dir,
   demo)`.
2. `refresh.py` (top level) runs `importer.import_folder` on `raw/` and `events.csv`. The import
   also loads `raw/ing/auszug` as the dashboard does, so two statements of one date with other
   positions fail it (as the failure `ing/auszug`). It stops
   there if a file failed (nothing was written), in demo mode, or when the store has no events.
3. Otherwise it runs `market.securities.add_open_positions`. An error there is reported in
   `securities_error` and the run goes on, because the tickers already in the map can be priced.
4. Then it starts the fetch command of `market` as a child process (`python -m`, `--json`) with
   the same interpreter and a 600 s timeout, and reads the last non-empty line of its output. No usable line, a crash or a
   timeout gives `prices_status` `error` with a fixed text that names `just fetch-market-verbose`.
5. A `ParseError` (or subclass) or a `ChecksumError` that leaves any endpoint is caught by
   an exception handler, which returns `ApiError` with the matching kind and status. The import
   itself reports these per file.

6. `gibbon_finance.dashboard` reads the folder once per request, the health report included, and replays
   the ledger once per date. `load`, `load_scope` and `load_plan` share that reading; a scope is
   the same calculations on its ISINs. The benchmarks' cache is read only for a comparison. `load_editor` and
   `save_strategies` serve the strategy editor, `load_exposure` and `save_exposure` the exposure
   editor, `load_goal` and `save_goal` the goal editor.

## Decisions and reasons
- **A broken optional file is not an error response.** A bad `goal.json`, `strategies.json`
  (or a member that stopped being an ETF), `exposure.json` or `benchmarks.csv` (or the cache file
  of a benchmark) fills `goal_error`, `strategies_error`, `exposure_error` or `benchmark_error`, and the rest
  of the dashboard loads. Only the strategy that has the problem is left out.
- **The editor refuses a file it cannot read,** so saving can never throw away its contents.
- **A write must be JSON, or a picture for the upload, and come from this machine.** Another web
  page can make a browser send a form or a plain-text request to localhost, but not a JSON or an
  `image/*` one without a preflight, which this API never allows; and any `Origin` other than
  `http://localhost:5173` or `http://127.0.0.1:5173` (the Vite dev server, pinned by `just dev`)
  is refused. A request without an `Origin` (not a browser) is allowed. Opening the app on
  another port makes every write a 403.
- **A picture is the raw body, not a multipart form.** A multipart request needs no preflight, so
  another page could send one. Reading stops after 5 MB.
- **Scopes are loaded one at a time.** Computing all of them in `/api/dashboard` would multiply
  its slowest part (one ledger per statement).
- **`ApiError` instead of FastAPI's `{"detail": …}`.** The UI reads one error shape for every
  failure. The `kind` tells the UI what to show.
- **Errors use the exception type, not the message.** Handlers are registered per class, and
  Starlette picks the most specific class, so `UnsupportedDocumentError` wins over `ParseError`.
  Rejected: string matching on messages.
- **The user copies the PDFs into the data folder; there is no upload** (user, 2026-12-08). The
  one-file upload and preview endpoint was removed when the page started to import.
- **One import at a time.** A lock covers the whole run, so two presses cannot write the same
  files or fetch twice at once. The second request waits. It does not cover a terminal command.
- **The fetch is a child process** (user, 2026-12-08), so the server never imports network code.
  `just dev` installs the `market` extra and the child uses the same interpreter. Rejected:
  importing `fetch`; starting `uv run` from the server (installs at the button press).
- **The import button is behind the write guard,** so another web page cannot start a fetch.
- **Demo mode skips the securities step and the fetch.** The demo folder is committed.
- **Bind to `127.0.0.1`.** Only this machine can reach the API. Vite proxies `/api`, so the
  browser makes same-origin requests. No CORS middleware is needed, and none is added.
- **Only the hosts `localhost` and `127.0.0.1`.** `TrustedHostMiddleware` answers any other
  `Host` header with 400 (plain text, not an `ApiError`), so a page on an attacker's name that
  was re-pointed to 127.0.0.1 (DNS rebinding) cannot read the API. It ignores the port. `[::1]`
  or a LAN name gets 400 too.
- **No FastAPI docs pages** (`/docs`, `/redoc`, `/openapi.json` are 404). They load scripts from
  a CDN. The TS types come from `gibbon_finance.api.schema`, not from `app.openapi()`.
- **Models are the TS source.** `extra="forbid"` means no index signatures in the generated
  types. Serialisation mode turns `Decimal` into a JSON string, so TS sees `string`.
- **The API rounds, once.** Analytics keep exact `Decimal`. A response field typed `Cents`
  (`models.py`) rounds money and percentages to `0.01` (`ROUND_HALF_UP`) when the model is built.
  Quantities and typed targets stay `Decimal` and keep their printed precision. The UI does no arithmetic, and `formatAmount` prints every digit it receives, so a
  28-digit ledger value must never reach it.
- **`/api/dashboard` is a sync `def`.** It reads files and parses PDFs on a cold cache, so
  FastAPI runs it in a worker thread and the event loop stays free. Statements are parsed once per
  file version (`gibbon_finance.inputs` cache, in memory).
- **`checks` is always present in `ApiError`.** Non-checksum errors send `"checks": []`, so the
  UI reads one shape.

## Invariants and gotchas
- Every error response is an `ApiError`. Do not raise `HTTPException` in new code. A FastAPI
  validation error is turned into `invalid_config` with the field names only, never what was sent.
- `/api/import` goes online unless `GIBBON_FINANCE_DEMO=1`. Agents never call it without that, and every
  test of it sets it or replaces `gibbon_finance.refresh._run_fetch`. `refresh` looks that function up
  at call time, so the replacement works.
- The fetch output names tickers. It is read, never logged. The browser gets the tickers that
  failed, not the reasons.
- A new write endpoint needs `dependencies=[Depends(_local_json_write)]` (or
  `_local_image_write`). Never add CORS
  middleware: the guard relies on the preflight failing.
- Nothing is logged beyond FastAPI's default access log (method, path, status). Never log the
  file name, the body, or any parsed value.
- The error `message` can contain parsed text (for example an unknown cost line). It goes to the
  local browser only.
- `/api/dashboard` returns real numbers. Agents never call it while `GIBBON_FINANCE_DATA_DIR` points at
  real data; they use `just dev-demo` (see `OVERVIEW.md`).

### Status by error kind
| Kind | Status | When |
|---|---|---|
| `invalid_file` | 400 | a picture over 5 MB or not of its sent type |
| `unsupported_document` | 422 | an unknown ING document or a trade not in EUR (the import reports these per file instead) |
| `parse_error` | 422 | a value or line the parser does not know, a missing field, an unreadable PDF, or an invalid statement JSON (the message names the file and fields) |
| `checksum_mismatch` | 422 | a parsed event fails a check (`checks` lists all checks) |
| `invalid_config` | 422 | a strategies, exposure or goal file or body breaks a rule (the message names keys and positions), or a request parameter is invalid (field names only) |
| `not_found` | 404 | an unknown scope or strategy id, or picture name |
| `forbidden` | 403 | a write that is not JSON (for the upload: not an accepted picture type) or has an `Origin` other than the dev server's |
| `data_error` | 500 | `/api/import`: the store is invalid or a stored trade conflicts with a PDF (`StoreError`, `StoreConflictError`). `/api/dashboard`: a stored file is invalid (`StoreError`, `LedgerError`, `AdjustmentsError`, `SecuritiesError`, `CacheError` of a holding). The message names the line and field, never a value. A broken `goal.json` or `benchmarks.csv`, or a broken cache file of a benchmark, is not an error response of `/api/dashboard`: see `goal_error` and `benchmark_error` |

## How to extend
- **A new figure on an existing result:** add the field to the analytics dataclass and, with the
  same name, to the model (`Cents` for money or a percentage). `app.py` builds those models by
  attribute name and needs no change. A model it fills by hand (`StrategyOverview`, `Dividends`,
  `ExposureView`, `Health`) does.
- **A new endpoint:** add it to `app.py`, add its response model to `models.py`, regenerate the
  TS types (`just types`), and add a test in `tests/test_api.py` with the fixture text.
- **A second source module:** add it to `importer.MODULES`. The API needs no change.
- **A new error kind:** add it to the `Literal` in `ApiError`, add the handler, regenerate the types.

## Known gaps
- `httpx` is a test dependency. Starlette's TestClient warns that `httpx2` is the newer name.
  The warning is harmless. Switching it is a dependency change, not part of iteration 1.
- An import has no progress and no cancel. A reload does not stop it. The run parses every PDF
  again and waits at least a second per ticker. The Vite proxy sets no timeout.
- Nothing is sent until the run ends. Whether a browser gives up on a run of more than about a
  minute is not checked. If one does, run the import in the background and poll for the result.
- A real fetch through the button was never run by an agent or a test.
