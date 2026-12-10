# exposure

## Purpose
The country and sector shares of each ETF, in `data/exposure.json`. The user copies them from a
fund's factsheet. It computes nothing; `analytics.exposure` does.

## Interface
- `Fund(isin, as_of, countries, sectors)`, `Share(name, pct)`, `SECTORS`, `ExposureError`.
- `parse_exposure(data) -> list[Fund]`: checks `{"version": 1, "funds": [...]}`. Used by the API.
- `read_exposure(path) -> list[Fund]`: a missing file is `[]`. Used by `dashboard`.
- `write_exposure(path, funds)`: checks, then replaces the file atomically.

## How it works
Reading and writing go through `core.jsonfile`. Shares are written as strings.

## Decisions and reasons
- **Typed by hand.** No free source for fund breakdowns was found (2026-12-07).
- **Countries are free text, sectors a fixed list** (the 11 GICS sectors and `Other`), so sector
  slices stay comparable across funds.
- **A list may add up to less than 100.** Factsheets often show only the largest entries; the
  rest is `Other`. More than 100 is rejected.
- **An empty list means not entered**, so a fund with sectors only has no country data.
- **No check against `securities.csv`.** Data for a sold ETF stays and is simply not used.

## Invariants and gotchas
- One entry per ISIN; a name at most once per list, ignoring case.
- `No data` (`NO_DATA`) is reserved: it is the chart's own row for holdings without data.
- Error texts name keys and positions, never values.
- A renamed ISIN needs its data entered again under the new one.

## How to extend
A new attribute of a fund: add a field to `Fund` (optional, so old files still load), then to
`analytics.exposure` and the editor.

## Known gaps
- Factsheet figures are rounded and can add up to a little over 100; the user must then lower one.
- Two spellings of a country in different funds are two slices. The editor suggests names already
  used.
