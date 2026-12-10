# Gibbon Finance

A local, personal finance visualiser for an ING (Germany) depot. It reads the PDFs the bank
sends, checks the numbers, and shows your depot as a dashboard in the browser.

Everything runs on your machine. Your PDFs and data stay in `data/`, which git ignores.

**Not affiliated with ING.** Gibbon Finance is an independent project. It is not financial, tax or
investment advice: the numbers are only as good as the PDFs and the market data you give it, so
check anything you act on. See [LICENSE](LICENSE) (MIT).

## Your data
- Your PDFs, `data/events.csv` and every other file you create live in `data/`. Git ignores that
  folder, and the app never uploads those files.
- The only step that goes online is the price fetch (`just fetch-market` or the Import button). It
  sends tickers and dates to Yahoo Finance. See "Fetch prices and dividends" below.
- Do not commit your own `data/` folder or your own PDFs.

## Requirements
- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Node.js and [pnpm](https://pnpm.io/)
- [just](https://github.com/casey/just)

## 1. Install and try the demo
```sh
git clone <this repo>
cd gibbon-finance
just setup        # Python and web dependencies
just dev-demo     # backend and web app on synthetic demo data
```
Open http://localhost:5173. The demo data lives in `tests/fixtures/demo/` and shows what every
file below looks like. The demo never goes online.

## 2. Add your own data
Create a `data/` folder in the repository root. When you are done it looks like this:

```
data/
  raw/ing/                 your ING trade PDFs (Kauf, Verkauf, Kauf aus Sparplan)
  raw/ing/auszug/          your ING Depotauszug PDFs (depot statements)
  events.csv               written by the import
  securities.csv           written by the import, you fill in the tickers
  adjustments.csv          by hand, only if the reconcile asks for it (see below). Back it up
  benchmarks.csv           optional, by hand
  market/                  price cache, written by the fetch
  goal.json, strategies.json, exposure.json, goal-images/   written by the /config page
```

### Required: the PDFs
1. Download your trade confirmations (Wertpapierabrechnung) from ING and put them in
   `data/raw/ing/`. Subfolders are fine.
2. Download your depot statements (Depotauszug) and put them in `data/raw/ing/auszug/`. The app
   uses them to check its own positions and as a fallback value.

### Import
```sh
just import                 # PDFs → data/events.csv (safe to run again)
just securities-template    # adds a blank row to data/securities.csv per open position
```

### Required: fill in `securities.csv`
One row per security. Only `isin` is mandatory, but without a `ticker` the app has no market
price for that position.

| Column | Meaning |
|---|---|
| `isin` | filled in by the template |
| `ticker` | the Yahoo Finance ticker, e.g. `EUNL.DE`. Use a EUR listing: other currencies are not converted yet |
| `sector`, `region`, `asset_class`, `currency` | used to group the distribution charts, e.g. `Technology`, `USA`, `ETF`, `EUR` |
| `note` | free text. The template puts the security name here |

### `adjustments.csv`: fix gaps in your history
The app rebuilds every position from your PDFs, oldest lot first (FIFO). Some history is not in any
PDF: shares you held before your first PDF, a stock split, or an ISIN that changed. You describe
those by hand in `data/adjustments.csv`. The import never writes this file, so **keep a backup of
it**. If the file is missing, the app does not complain: it treats it as "no adjustments".

**Do you need it?** Run `just reconcile-verbose`. It rebuilds your positions and compares them with
the figures ING prints (the realised gain on each sell, and the quantities on each Depotauszug).

```
events: 40 buys, 6 sells; adjustments: 0
sells: 3 exact, 0 within tolerance, 1 mismatched, 0 without ING figure, 2 uncovered
statements: 4; positions: 12 matched, 5 mismatched
verdict: failed
```

Exit code `0` and `verdict: passed` mean you need nothing. Otherwise, the detail lines show where
the history has a gap. There are three kinds:

| Line (after the summary) | Columns | What it means |
|---|---|---|
| `ing:123.001 DE000… 3.00 540.00` | order, ISIN, missing quantity, missing cost | A **sell** of more shares than your PDFs show you bought (an *uncovered* sell). The last column is the cost of the missing shares that ING's own gain figure implies, or `-` if the PDF has no gain. Fix: an `opening_lot` row. |
| `ing:123.001 DE000… 650.00 200.00 450.00 3.00 400.00` | order, ISIN, our gain, ING's gain, difference, quantity, ING's cost | A sell where our gain differs from ING's. Usually the same cause: a missing or wrong lot cost. |
| `2024-06-30 DE000… 40 50` | statement date, ISIN, our quantity, the statement's quantity | Our quantity on that Depotauszug differs from ING's. Compare the dates: |

Reading the statement lines (`ours` first, then `statement`):
- **Ours is smaller than the statement, or `0`:** a buy is missing. Add its PDF, or add an
  `opening_lot` dated just before that date.
- **Ours is larger than the statement:** a sell is missing, or a split or ISIN change happened.
- **`None` in the last column:** the statement does not list that ISIN at all, but we hold it. The
  shares were sold or moved without a PDF, or the ISIN changed (`isin_change`).
- **The quantities differ by a factor** (for example 4×): a `split`.

**Add a row, run `just reconcile-verbose` again, and repeat** until the verdict is `passed`. Fix the
oldest date first: an older lot changes what every later sell consumes.

#### The file
One header line, then one row per correction. The header must be exactly this:

```csv
kind,date,isin,new_isin,ratio,qty,cost,note
opening_lot,2020-12-31,DE0001234567,,,40,2800.00,bought before my first PDF
split,2023-06-15,US0001234567,,4,,,4-for-1 split
isin_change,2022-03-01,IE00OLD00001,IE00NEW00001,,,,fund renamed
```

| `kind` | Fill in | Leave empty | Meaning |
|---|---|---|---|
| `opening_lot` | `date`, `isin`, `qty`, `cost`, `note` | `new_isin`, `ratio` | You held `qty` shares on `date` that no PDF shows you buying. `cost` is the **total** cost in EUR for all of them, fees included, not per share. |
| `split` | `date`, `isin`, `ratio`, `note` | `new_isin`, `qty`, `cost` | Every open share of that ISIN is multiplied by `ratio`: `4` for 4-for-1, `0.1` for a 1-for-10 reverse split. The total cost does not change. |
| `isin_change` | `date`, `isin` (old), `new_isin`, `note` | `qty`, `cost` | Your open shares move to the new ISIN. `ratio` is optional: empty means 1:1, `0.1` means 10 old shares become 1 new one. |

Rules:
- `date` is `YYYY-MM-DD`. A row is applied **before** the trades of that day.
- Numbers use a decimal point (`2800.00`), with no thousands separators and no `EUR`.
- Every row needs a `note`. Write why the row exists, so you understand it next year.
- The file must be UTF-8 (Excel's "CSV UTF-8" is fine). A bad row stops the run with the line
  number and the field name, never the value.
- An ISIN has 12 characters: two letters, nine letters or digits, and a last digit.

#### Where the numbers for an `opening_lot` come from
- **Best:** your own records of the original purchase: date, quantity, and the total you paid.
  The date and cost also feed the return figures (XIRR), so a real purchase date is better than a
  made-up one.
- **If you only know ING's gain:** use the last column of the *uncovered* line (the implied cost of
  the missing shares). Be aware that this makes that one sell's check match by construction, so it
  is no longer independent evidence. The statement quantities remain independent.
- **A savings-plan buy whose PDF you lost:** a row with an assumed cost and a `note` starting with
  `TODO`. **Delete the row when you import the missing PDF**, or the shares are counted twice.

### Optional: `benchmarks.csv`
Up to 4 tickers (EUR listings) to compare your returns against:

```csv
ticker,label
EUNL.DE,MSCI World
```

### Fetch prices and dividends
```sh
just fetch-market
```
This is the **only** step that goes online. It sends the tickers and a date range to Yahoo
Finance. It never sends ISINs, names, quantities or amounts. Yahoo still sees your IP address
and the list of tickers. The results are cached in `data/market/`; the app works offline from
there.

## 3. Run the app
```sh
just dev
```
Open http://localhost:5173.

- **Dashboard (`/`):** value over time, holdings, distribution, returns, best and worst trades,
  dividends, benchmarks.
- **Config (`/config`):** set a savings goal (with your own pictures), group ETFs into
  strategies with target weights, and enter country and sector shares per fund. These are saved
  to `data/` for you; you do not edit those files by hand.
- **Import (`/import`):** one button that runs the import, the securities template and the price
  fetch. Use it from now on: drop new PDFs into `data/raw/ing/` and press Import. It goes online
  for the price fetch.
- The gear in the top bar switches language (English or German) and theme.

## Development
- Start with [OVERVIEW.md](OVERVIEW.md). It describes the design and links to each module's
  `ARCHITECTURE.md`.
- `just` lists all commands. `just check` runs lint, tests, type and privacy checks. It uses test
  fixtures only and never opens `data/`.
- The test fixtures in `tests/fixtures/` are invented: they have the layout of real ING documents,
  but every identifier, date and amount is made up. If you add a fixture from your own PDF,
  replace every value before you commit it (see [tests/ARCHITECTURE.md](tests/ARCHITECTURE.md)).
