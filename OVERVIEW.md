# Gibbon Finance: overview

Read this file first. It links to the `ARCHITECTURE.md` of every module.
It describes what exists today.

## What the project is
A local, personal finance visualiser. Banks give PDFs only. The app parses each PDF once into
data, checks the numbers, and later shows charts. Stocks come first.

The dashboard (`/`) shows the depot value and cost over time, key figures, the value split by
position, sector, region, class and currency, the holdings, the returns (XIRR and TWR), the best
and worst trades (with or without dividends), an estimate of the dividends, a comparison with benchmarks, and, with a
goal set on `/config`, the progress to it and a projection of the depot value. The goal card shows
the user's own pictures: the first from the start, the last once the goal is reached, the others
swapping in at equal steps between. ETFs can be bundled
into strategies with target weights (edited on `/config`), with a rebalancing plan; returns,
benchmark and projection can be shown for one part of the depot. With fund data typed in on
`/config`, a strategy also shows its countries and sectors.
Values come from the ING Depotauszug PDFs; the user can add market prices and dividends from
Yahoo with `just fetch-market` or the Import button, and the app works from the cache afterwards.
`/import` has one button: it imports the PDFs in `data/raw/ing/`, adds a blank row to
`data/securities.csv` for each new open security and fetches prices and dividends (it goes
online). The UI is in English or German, picked with the theme from the gear in the top bar;
numbers and dates stay in German format.

## Flow
```
PDF → module (parse) → Event → checks (verify) → importer → store (events.csv)
                                                  ↘ events.csv + adjustments.csv → ledger → reconcile
                                                    (later: ledger → derived JSON)
Depotauszug PDF → modules/ing (parse_statement) → Statement ─────────────↗ (reconcile)

web (/import) → API (POST /api/import) → refresh.py:
        importer → market.securities (blank rows) → market/fetch (child process, uses the network)

events.csv + adjustments.csv + statements (+ securities.csv + benchmarks.csv + goal.json + market/ cache)
        → dashboard.load → analytics (pure) → API (/api/dashboard) → web UI
events.csv + adjustments.csv + value points + dividend flows
        → analytics.performance / analytics.trades (pure) → API (/api/dashboard) → web UI
benchmarks.csv + market/ cache + cash flows
        → dashboard.load → analytics.benchmark (pure) → API (/api/dashboard) → web UI
goal.json + depot value + performance
        → dashboard.load → analytics.goal (pure) → API (/api/dashboard) → web UI
strategies.json + holdings + ledger
        → dashboard.load / load_scope / load_plan → analytics.strategy, analytics.scope (pure)
        → API (/api/dashboard, /api/scope, /api/strategy/{id}/plan) → web UI
exposure.json + holdings → dashboard.load → analytics.exposure (pure) → API (/api/dashboard) → web UI
web editors (/config) → API (PUT /api/strategies, /api/exposure, /api/goal; POST /api/goal/images)
        → data/strategies.json, data/exposure.json, data/goal.json, data/goal-images/
          (the only files the API writes, besides those of the Import button:
           data/events.csv, data/securities.csv, data/market/)
just fetch-market or the Import button (the user) → market/fetch (uses the network)
        → data/market/*.csv  (the only writer)
```

## Module map
| Module | Purpose |
|---|---|
| [src/gibbon_finance/core/ARCHITECTURE.md](src/gibbon_finance/core/ARCHITECTURE.md) | Numbers, Event and Statement types, checksums |
| [src/gibbon_finance/modules/ARCHITECTURE.md](src/gibbon_finance/modules/ARCHITECTURE.md) | Source-module contract |
| [src/gibbon_finance/modules/ing/ARCHITECTURE.md](src/gibbon_finance/modules/ing/ARCHITECTURE.md) | ING PDF parser: Kauf, Verkauf, Depotauszug |
| [src/gibbon_finance/store/ARCHITECTURE.md](src/gibbon_finance/store/ARCHITECTURE.md) | The events.csv store |
| [src/gibbon_finance/ledger/ARCHITECTURE.md](src/gibbon_finance/ledger/ARCHITECTURE.md) | FIFO ledger, adjustments, reconciliation |
| [src/gibbon_finance/market/ARCHITECTURE.md](src/gibbon_finance/market/ARCHITECTURE.md) | Securities map, price and dividend cache, the opt-in fetch command |
| [src/gibbon_finance/goals/ARCHITECTURE.md](src/gibbon_finance/goals/ARCHITECTURE.md) | The goal file (`data/goal.json`: target, projection inputs, picture order) and the pictures in `data/goal-images/` |
| [src/gibbon_finance/strategies/ARCHITECTURE.md](src/gibbon_finance/strategies/ARCHITECTURE.md) | The strategies file (`data/strategies.json`): ETF bundles with target weights |
| [src/gibbon_finance/exposure/ARCHITECTURE.md](src/gibbon_finance/exposure/ARCHITECTURE.md) | The exposure file (`data/exposure.json`): country and sector shares per ETF |
| [src/gibbon_finance/analytics/ARCHITECTURE.md](src/gibbon_finance/analytics/ARCHITECTURE.md) | Pure portfolio figures: value history, holdings, distribution, realised gain |
| [src/gibbon_finance/api/ARCHITECTURE.md](src/gibbon_finance/api/ARCHITECTURE.md) | FastAPI endpoints |
| [tests/ARCHITECTURE.md](tests/ARCHITECTURE.md) | Test strategy and anonymised fixtures |
| [web/ARCHITECTURE.md](web/ARCHITECTURE.md) | SvelteKit dashboard, import page, style guide |

## Privacy rules
- No personal data leaves the machine. The one outbound call is the price fetch, started only by
  the user: with `just fetch-market` or with the Import button. It sends tickers (of the holdings
  and of the benchmarks) and a date range to Yahoo, never an ISIN, name, quantity or amount.
  Nothing else in the app or the API goes online. Yahoo still sees this machine's IP address, the
  full set of tickers (a fingerprint of the portfolio) and the first trade date. The yfinance
  library keeps its own cookie and cache folder outside `data/`.
- PDFs and personal data stay in `data/` (gitignored).
- Committed test fixtures contain trade data but no identity data. Do not push to a public remote.
- Agents never read or print files under `data/`, and never print raw extracted PDF text.
  Anything an agent reads is sent to a model API.
- The only network code is `src/gibbon_finance/market/yahoo.py`, in an optional extra. The API never
  imports it or `market/fetch.py`: the Import button runs the fetch as a separate process
  (`src/gibbon_finance/refresh.py`, the one place outside `market/` that names the module). With
  `GIBBON_FINANCE_DEMO=1` (`just dev-demo`) the button never fetches. `just privacy-check` enforces the
  import rules.
- Agents never make a real fetch: no `just fetch-market`, and no Import button or
  `POST /api/import` without `GIBBON_FINANCE_DEMO=1`.
- The backend has no HTTP client in `src/`. The frontend uses relative `/api` URLs only.

## Cross-cutting conventions
- **Decimal as string:** all money is `decimal.Decimal`, kept at printed precision. JSON sends it
  as a string. The UI converts to a number only for display.
- **Sign convention:** `qty`, amounts and taxes are ≥ 0. `type` gives the direction.
- **event_id:** `f"{source_module}:{order_number}"`, e.g. `ing:100000007.001`. The `.001` suffix is kept.
- **Event.time:** the execution time, optional in the model. The ING parsers require it. The
  ledger uses it to order trades within a day.
- **Python is the source of truth for types.** TypeScript types are generated (`just types`).
- **Docs:** every module has an `ARCHITECTURE.md` with the fixed headings. Update it in the same
  change as the code. `just docs-check` checks structure only.

## Commands
| Recipe | Does |
|---|---|
| `just setup` | `uv sync` (and `pnpm --dir web install` once web exists) |
| `just dev [DATA_DIR]` | backend on 127.0.0.1:8000 (no access log: requests carry amounts in the URL) and Vite on localhost:5173, reading `DATA_DIR` (default `data`). Installs the `market` extra, so the first run downloads the library; the Import button **uses the network** |
| `just dev-demo` | the same on the synthetic demo data in `tests/fixtures/demo`, with `GIBBON_FINANCE_DEMO=1`: the Import button only imports |
| `just demo-data` | regenerate that demo data |
| `just test` | `uv run pytest -m 'not real_data'`. Fixtures only: it never opens `data/` |
| `just test-real` | the smoke test on the real PDFs in `data/raw/ing/` (run by the user, not the agent) |
| `just lint` | `ruff check` and `ruff format --check` |
| `just types` | regenerate `web/src/lib/generated/api-types.ts` |
| `just types-check` | fail if the generated types are stale |
| `just fixture PDF NAME` | anonymised text fixture from a PDF |
| `just survey DIR` | how many distinct PDF layouts a folder holds, and which fixture is missing |
| `just import` | import every PDF under `data/raw/` into `data/events.csv` (idempotent) |
| `just import-verbose` | the same, printing the error message for each failure (run by the user, not the agent) |
| `just securities-template` | add a blank row to `data/securities.csv` for each open ISIN that lacks one. Counts only |
| `just fetch-market` | **uses the network**: fetch prices and dividends for the tickers in `data/securities.csv` and `data/benchmarks.csv` into `data/market/` (run by the user, not the agent) |
| `just fetch-market-verbose` | the same, naming the tickers that failed |
| `just reconcile` | build the ledger from `data/events.csv` + `data/adjustments.csv`, compare it to ING's gains and Depotauszug positions. Counts only. Exit `0` passed, `1` failed, `2` bad input, `3` no evidence |
| `just reconcile-verbose` | the same, with detail per sell and position (run by the user, not the agent) |
| `just docs-check` | every module has an `ARCHITECTURE.md` with the required headings and a link in this file |
| `just privacy-check` | no absolute URLs (in `.py`, `.ts`, `.js`, `.svelte`, `.css`, `.html`; only the one line in `api/app.py` that declares the write guard's dev-server origins is allowed) or network imports in app code; the fetch code is not imported outside `market/`; `data/` is ignored |
| `just check` | `lint`, `test`, `types-check`, `docs-check`, `privacy-check` and `pnpm --dir web check`. Fixtures only, safe for agents |

## Working agreement
- A plan is the contract between planner, implementer and reviewer. Plans are local files and are
  not part of the repository.
- Update the module's `ARCHITECTURE.md` in the same change as its code.
- Run `just check` before finishing a change.

## Glossary (German and ING terms)
| Term | Meaning |
|---|---|
| Wertpapierabrechnung | Securities settlement note (the document type) |
| Verkauf / Kauf | Sell / buy |
| Ordernummer | Order number |
| ISIN (WKN) | International and German securities IDs |
| Wertpapierbezeichnung | Security name |
| Nominale / Stück | Quantity |
| Kurs | Price per unit |
| Handelsplatz | Venue (Direkthandel = direct trade with the bank) |
| Ausführungstag / -zeit | Execution date and time. The event date. |
| Valuta | Settlement date (not used) |
| Kurswert | Gross amount (quantity × price) |
| Provision | Broker fee |
| Kapitalertragsteuer (KapSt) | Capital gains tax (25 %) |
| Solidaritätszuschlag (Soli) | Solidarity surcharge (5.5 % of KapSt) |
| Kirchensteuer | Church tax (not supported yet) |
| Quellensteuer (QuSt) | Foreign withholding tax |
| angerechn. ausl. QuSt | Foreign withholding tax credited against the tax base (not a cash item) |
| Verrechnungstopf | Loss offset pot for tax |
| Veräußerungsgewinn nach Differenzmethode | Realised gain, computed by ING (Differenzmethode: sale proceeds minus acquisition cost) |
| Veräußerungsverlust | Realised loss, printed with a minus sign; a positive one is a parse error |
| Anzahl Posten | Number of positions on a Depotauszug; checked against the parsed positions |
| Endbetrag zu Ihren Gunsten / Lasten | Net amount you receive / pay |
| Sparplan | Savings plan (recurring buy) |
| Depotauszug | Depot statement |
| Zwischensumme | Subtotal line (not a cost); checked against gross ± fees |
| Courtage | Exchange broker fee (sell only, seen alongside Provision) |
| Handelsplatzgebühr | Venue fee (sell only, seen alongside Provision) |
| Bruchstücksorder | Fractional residual order, a separate document next to its main order |

## What is built
- **Iteration 1 (walking skeleton):** upload an ING Verkauf PDF in the browser; values and checks show.
- **Iteration 2 (buys and storage):** ING Kauf parser (incl. Sparplan), the Verkauf layouts with
  Courtage and Zwischensumme, `events.csv` (idempotent, key = `event_id`), folder import of
  `data/raw/**`.
- **Iteration 3 (ledger) and 3b (hardening):** FIFO ledger, hand-kept `data/adjustments.csv`
  (split, isin_change, opening_lot), Depotauszug parser, `just reconcile`. The reconcile compares
  our positions to each statement and our realised gain to ING's `Differenzmethode`. A hand-kept
  opening lot can set its cost from a sell's own ING figure; such a sell check is exact by
  construction, and the statement quantities are the independent evidence.
- **Iteration 4 (market value and shape):** the dashboard with a card registry and design tokens,
  the securities map (`data/securities.csv`), the opt-in price and dividend fetch, current value at
  market price, the five distribution views and a dividend estimate.
- **Iteration 5 (performance):** XIRR and TWR for the depot, per year and per position, each with
  and without the estimated dividends; best and worst trades, realised and unrealised, ranked by
  €, % and % p.a. All before tax.
- **Iteration 6 (benchmark comparison):** `data/benchmarks.csv` (`ticker,label`, at most 4, EUR
  only) lists the benchmarks; the cash flows are simulated into each, and the benchmark card shows
  XIRR and final value against the depot's, with and without dividends.
- **Iteration 7 (goals):** a goal card and a projection card (pessimistic, base and optimistic
  cases from the depot's own full years of return, nominal or in today's money).
- **Iteration 8 (strategies and tabs):** dashboard sub-tabs, strategies with scopes and
  rebalancing, dividends in best and worst trades, country and sector exposure, and the
  distribution as bars or a pie.
- **Goal pictures and goal editor:** the goal is edited on Config → Goal and kept in
  `data/goal.json`, with your own pictures.
