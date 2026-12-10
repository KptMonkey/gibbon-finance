# strategies

## Purpose
Reads, checks and writes `data/strategies.json`: named bundles of ETFs with a target weight per
member. It does not compute values or trades (that is `analytics/strategy.py`) and it does not
decide who may write the file (that is `api`).

## Interface
`config.py`:
- `Member(isin, target_pct)`, `Strategy(id, name, band_pp, members)`, `StrategiesFile(version,
  strategies)`: frozen pydantic models, `extra="forbid"`.
- `read_strategies(path) -> list[Strategy]`: `[]` for a missing file. Raises `StrategiesError`.
- `parse_strategies(data) -> list[Strategy]`: the same checks on already decoded content.
- `write_strategies(path, strategies)`: checks, then replaces the file atomically.
- `member_problem(isin, securities, adjustments) -> MemberProblem | None` and
  `check_members(strategies, securities, adjustments) -> list[str]`: why a member cannot be one.
  The code is `no_securities_row`, `not_etf` or `isin_changed`; `check_members` writes it in
  words (`PROBLEM_TEXT`).
- `StrategiesError`: names keys and positions, never values.
- `MAX_STRATEGIES = 20`, `DEFAULT_BAND_PP = 5`, band range `0.5`-`50`, `ETF`.

The file (decimals are strings):

```json
{
  "version": 1,
  "strategies": [
    {
      "id": "core",
      "name": "Core",
      "band_pp": "5",
      "members": [
        { "isin": "XX0DEMOWRLD1", "target_pct": "70" },
        { "isin": "XX0DEMOEMRG2", "target_pct": "30" }
      ]
    }
  ]
}
```

## How it works
1. `read_strategies` returns `[]` when the file does not exist.
2. Otherwise it decodes the JSON (numbers as `Decimal`) and validates the whole file: each
   strategy, then ids, names (without case) and ISINs across strategies.
3. `write_strategies` validates the same way, writes a temp file in the same folder and renames it
   over the old one. Reading, writing and the error texts are `core.jsonfile`'s.
4. The map rules (`check_members`) are not part of reading. `securities.csv` can change under a
   valid file, so the caller decides what to do with such a member.

## Decisions and reasons
- **JSON, not TOML.** The API writes the file, and the standard library has no TOML writer.
- **Weights add up to exactly 100.** They are targets; a rounding allowance would hide a typo.
- **An ETF is in at most one strategy,** so the groups in the holdings never overlap.
- **A renamed ISIN is a problem, not followed silently.** The positions moved to the new ISIN, so
  the old member would hold nothing and the rebalancing check would say to buy it.

## Invariants and gotchas
- The file lists the user's ISINs. It lives in `data/` (gitignored); never read or print it.
- Error messages must stay free of values: they reach the UI and may reach logs.
- The temp file is created with mode `0600`, so the written file is readable by the owner only.
- Two browser tabs that save: the last write wins.

## How to extend
- **A new setting of a strategy:** add the field with a default to `Strategy`, so old files still
  read; raise `version` only for a change old files cannot satisfy.
- **Another asset class as member:** change `member_problem`.

## Known gaps
- No history of earlier targets: changing a weight changes how the past is judged too.
