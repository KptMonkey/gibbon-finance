# ledger

## Purpose
`ledger` builds a FIFO ledger from `core.Event` rows plus a small hand-kept correction file
(`Adjustment`), and reconciles it against two independent figures ING prints: the realised gain
per sell (Differenzmethode) and the open quantity per ISIN on a Depotauszug (depot statement).

It is pure: functions over `Event` and `Adjustment` in, data structures out. No PDF parsing, no
HTTP, and no file I/O with one exception: `read_adjustments` reads the one adjustments file. It
does not decide what counts as a duplicate trade (`store`'s job) or what a
document means (`modules`' job).

## Interface
- `adjustments.py`:
  - `AdjustmentKind`: `SPLIT`, `ISIN_CHANGE`, `OPENING_LOT`.
  - `Adjustment`: one hand-kept correction row. Frozen, `extra="forbid"`, `validate_default=True`,
    per-kind field constraints enforced by field validators. `validate_default` makes the rules
    run for an omitted field too, so a directly built `Adjustment` is checked like a CSV row.
    `new_isin` has the same ISIN pattern as `isin`.
  - `AdjustmentsError`: a stored adjustment row is invalid (wrong header, extra cells, or a bad
    field). Names the line and the field, never the value.
  - `read_adjustments(path) -> list[Adjustment]`: a missing file means no adjustments, not an
    error. The only file read in this package. Called by `reconcile.py`.
- `fifo.py`:
  - `Lot`, `TakenLot`, `Disposal` (property `gain`), `Uncovered`, `Position`, `Ledger`: plain
    dataclasses, the ledger's internal state and output.
  - `LedgerError`: an event cannot enter the ledger (a dividend, or a non-EUR event). Names the
    `event_id`.
  - `build_ledger(events, adjustments, as_of=None) -> Ledger`: the FIFO walk. Called by
    `reconcile.py`, once for the full ledger and once per statement with `as_of=statement.date`.
- `reconcile.py` (this package):
  - `GainCheck`, `PositionCheck`: one comparison result each.
  - `check_gains(ledger) -> list[GainCheck]`: one per disposal, against `disposal.gain_ing`.
  - `check_statement(ledger_at_date, statement) -> list[PositionCheck]`: our open qty per ISIN
    against a `core.Statement`'s printed qty.
- `cashflows.py`:
  - `CashFlow`: one signed flow.
  - `cash_flows(events, adjustments) -> list[CashFlow]`: before tax (buy `−net_amount`, sell
    `gross − fee`, opening lot `−cost`). Used by `analytics/performance.py` for XIRR and TWR.
    Ordered like the ledger, so a benchmark never funds a morning sell with an afternoon buy.
- `fifo.consume(lots, qty) -> (taken, missing_qty)`: takes `qty` from the front of `lots`,
  changing them. `build_ledger` sells with it; `analytics/strategy.py` estimates a sale with it on
  copies.
- `fifo.ledger_cache(events, adjustments) -> LedgerAt`: `build_ledger` that replays each date
  once (`None` is everything). Its ledgers are shared, so a caller must not change them.
- `fifo.trade_order(event) -> (time, rank, event_id)`: the order of one day's trades, shared by
  `build_ledger` and `cash_flows`.
- `src/gibbon_finance/reconcile.py` (glue, not in this package — see Invariants):
  - `run(events_path, adjustments_path, statements_dir) -> ReconcileReport`, `main(argv) -> int`.
    `run` reads the files and calls `reconcile(events, adjustments, statements, ledger_at)`, which
    the dashboard calls on the inputs it has already read.
  - `ReconcileReport.verdict` (`passed`, `failed`, `no_evidence`), `.no_evidence_code`
    (`NoEvidence`: `no_events`, `no_statements`, `no_positions_compared`, `no_ing_figure`) for
    the API, and `.no_evidence_reason`, the same in words (`NO_EVIDENCE_TEXT`) for the CLI.
  - Exit codes: `0` passed, `1` failed (a mismatch or an uncovered sell), `2` bad input, `3` no
    evidence (nothing was compared: no events, no statements, no statement positions compared,
    or sells exist but none has an ING figure). The fifth output line is `verdict: ...`.
  - `just reconcile` / `just reconcile-verbose`: counts only / with detail (user only). A
    mismatched sell prints `event_id isin ours ing difference qty ing_cost`, where `ing_cost` is
    the cost ING's figure implies for the whole sale (`proceeds − gain_ing`). An uncovered sell
    prints `event_id isin missing_qty missing_cost`.

## How it works
1. `build_ledger` turns every `Event` and `Adjustment` into one "step", sorted by
   `(date, adjustment first, time, rank, sort_key)`: adjustments come first (ties broken by file
   order, via Python's stable sort). Events then follow in execution `time` order. When times are
   equal, or when no event has a time, buys (rank `1`) come before sells (rank `2`), and ties are
   broken by `event_id`. An event without a `time` sorts at midnight. So a split or an opening
   lot applies before that day's trades, and a buy at 09:00 funds a sell at 15:00, but a sell at
   09:00 does not use a buy at 15:00.
2. It walks the sorted steps, keeping one FIFO list of open `Lot`s per ISIN:
   - buy / `opening_lot` appends a lot.
   - `split` multiplies every open lot's `qty` by the ratio; `isin_change` moves every open lot to
     the new ISIN (same scaling). If the new ISIN already holds lots (a merger, or an opening lot
     on the new ISIN), the two lists are merged and sorted by lot date. The sort is stable, so on
     equal dates the lots already held come first.
   - sell consumes oldest lots first. Taking a **whole** lot takes its exact remaining cost (no
     formula); a **partial** take is `lot.cost × taken_qty / lot.qty`, then `lot.cost -=
     taken_cost`. Subtracting (not recomputing) keeps the lot's remaining cost exact, so the total
     cost of a lot never drifts even across many partial sells of the same lot. If lots run out, the
     shortfall is recorded as `Uncovered`, not raised.
3. `check_gains` rounds `proceeds − cost` to the cent (`ROUND_HALF_UP`) and compares it to ING's
   printed figure: equal → `exact`; within `0.01 × (lots consumed)` → `tolerance` (ING rounds per
   lot); otherwise → `mismatch`; no printed figure → `no_ing_figure`.
4. `check_statement` compares our open qty to the statement's printed qty, rounded to *its*
   printed precision (a statement may print fewer decimals than our 5 dp Sparplan lots).

## Decisions and reasons
The decisions that concern this package:
- **History gaps are a hand-kept CSV**, not a parser. No format exists for ING's corporate-action
  or transfer PDFs. `split`/`isin_change`/`opening_lot` rows, each with a `note`, cover a split
  (e.g. Example Devices 4:1), an ISIN change (e.g. a ticker/registration change), and a lot that predates the
  earliest PDF. The ledger never guesses; a sell it cannot cover is reported, not silently matched.
- **Lot cost = `net_amount`** (buy) or the adjustment's `cost` column (opening lot) — both already
  include fees, matching ING's Anschaffungskosten.
- **Sell proceeds = `gross_amount − fee`.** Taxes are excluded, matching the Differenzmethode.
- **No rounding inside the ledger.** Rounding only happens when comparing to a printed figure
  (`check_gains`, `check_statement`). This is why full-lot consumption is special-cased (see
  Invariants) rather than always using the generic formula.
- **FIFO ordering by `(date, adjustment first, time, rank, event_id)`**, not by file order. The
  execution `time` (`Event.time`, which every ING trade document prints) gives the real order
  within a day. Without it, buys rank before sells. Matching quantities alone cannot show which
  lot a sell consumed; the per-sell check against ING's gain is the independent evidence for it.
- **Verdict separates "matched" from "nothing compared".** Exit `0` means real evidence was
  compared and matched. Sells without an ING figure are printed as unverified and do not fail a
  run that compared others.
- **Uncovered sells are recorded, never raised.** Raising at the first one would hide the rest,
  and the user needs the full list (via `--verbose`) to write adjustment rows.
- **A `DIVIDEND` event or a non-EUR event raises `LedgerError`.** Neither exists in the data yet;
  failing loudly is cheaper than silently mishandling them once iteration 4 adds dividends.
- **Cash flows are before tax**: buy `−net_amount` (fees included), sell `+(gross − fee)` (the
  same as `Disposal.proceeds`), opening lot `−cost` on its date. Splits and ISIN changes move no
  cash. Before tax because dividends are gross and the final value is pre-tax; a post-tax sell
  would mix bases in XIRR and TWR.
- **Dataclasses, not Pydantic, for ledger internals** (`Lot`, `Disposal`, `Position`, `Ledger`,
  `Uncovered`, `CashFlow`, `GainCheck`, `PositionCheck`). `Adjustment` (a validated input, like
  `Event`) is Pydantic. This matches the rest of the repo: Pydantic at boundaries, dataclasses
  inside.
- **No `polars`.** FIFO is a sequential walk over a few hundred rows; polars has no exact
  `Decimal` arithmetic suitable for checksums.

## Invariants and gotchas
- Pure, except `read_adjustments`, which reads one file. It imports only `gibbon_finance.core`, nothing
  from `modules`, `store` or `api`. `read_adjustments` stays here rather than moving to `store`,
  because `store` would then import `ledger`. Only `src/gibbon_finance/reconcile.py` (outside this
  package, like `importer.py`) does PDF I/O and calls `gibbon_finance.modules.ing` directly.
- **`missing_cost` in `--verbose` is the uncovered part of one sale**, not the cost of the missing
  lot: `proceeds − gain_ing − disposal.cost`. It equals the lot's cost only when that sell is the
  first sell of the ISIN that needs the lot. If earlier sells of the same ISIN were covered by
  later buys (the missing lot is the oldest, so FIFO would have used it first), the uncovered
  line shows up on the last sell and its figure is only that sell's share. For an ISIN that is
  now fully sold, the lot's cost is the sum of the gain differences of all its mismatched sells.
  Re-run to confirm. With several uncovered ISINs, fix the oldest first; verbose lines are ordered
  by date, oldest first.
- **Full-lot consumption bypasses the multiply/divide formula.** `lot.cost × taken_qty / lot.qty`
  rounds at Decimal's 28-significant-digit context precision; when `taken_qty == lot.qty`, that
  rounding can lose a cent even though the mathematical answer is just `lot.cost`. `_apply_event`
  takes `lot.cost` directly in that case. Removing this special case breaks exact cost
  conservation on a repeatedly-partially-sold lot (see test case B).
- Total lot cost is conserved exactly: subtracting `taken_cost` from `lot.cost` on every take,
  rather than recomputing each lot's cost independently, means the sum of a lot's disposals plus
  its remaining cost always equals its original cost, to the last decimal digit.
- `isin_change`'s `ratio` is `None` when the ISIN change is 1:1; the model keeps it `None`
  (frozen), and `_apply_adjustment` treats `None` as `1` — that is the one place this happens.
- `Ledger.positions` only holds ISINs with open qty `> 0`. A fully-sold ISIN (qty exactly `0`, as
  in a split-free full liquidation) is absent, not a zero entry.
- `TakenLot.source_id` is the buy's `event_id`, or `f"adjustment:{line}"` where `line` is the
  1-based row index of that `opening_lot` in the adjustments list — not the CSV's file line
  number (which also counts the header). `TakenLot.date` is the lot's date; it survives an
  `isin_change`.
- **`adjustments.csv` is read as `utf-8-sig`** (Excel saves a byte order mark), and a file that is
  not UTF-8 raises `AdjustmentsError("adjustments.csv: not UTF-8 text")`, never the bytes.

## How to extend
- **A new adjustment kind:** add it to `AdjustmentKind`, add its field constraints as
  `@field_validator`s on `Adjustment` (reading `info.data["kind"]`), handle it in
  `_apply_adjustment`, and add a hand-computed test case to `test_ledger_fifo.py` in the style of
  cases A–K.
- **Dividends (iteration 4):** `build_ledger` currently raises on any `DIVIDEND` event. Replace
  that branch with real handling (cash flow, no lot effect) once the dividends module exists;
  `cash_flows` will need a case for it too.

## Known gaps
- **Statement cut-off is by trade date, not Valuta (settlement date).** `Event` has no settlement
  date field. If ING lists holdings by Valuta, a buy executed just before a statement date (and
  settling after it) will show as a mismatch. The fix is a new `valuta` field on `Event`, not a
  special case here.
- **The statement check found a missing PDF in the first real sweep.** On the latest statement
  only, one ISIN showed slightly more units than ours (about one unit); every earlier statement
  matched. The ISIN had no trade near the statement date, so the Valuta gap was ruled out. The
  gap matched a savings-plan buy that had no PDF. It is bridged by an `opening_lot` row in
  `data/adjustments.csv` with an assumed cost, tagged `TODO`. The row must be
  deleted once the PDF is imported, or the units count twice.
- **An `isin_change` merge sorts lots by date only.** If two lots share a date, the existing lots
  come first, not the earlier execution time. Two same-day buys across an ISIN change could be
  consumed in the wrong order. Not seen in the data. Fixing it needs a `time` field on `Lot`.
- **Reverse-split cash for fractional shares is not modelled.** Not seen in the data; `split`
  only scales quantity, never produces a cash flow.
- **A `Ledger` with `uncovered` entries is not refused by this package.** Any future analytics
  built on `Ledger` (iteration 4+) must check `ledger.uncovered == []` itself before trusting
  `positions` or `disposals` for that ISIN.
- **Same-second partial fills fall back to `event_id`.** Each fill is one FIFO step with its own
  order suffix, so the order is stable, but it is unproven against ING.
- **A run can pass with unverified sells** (no printed ING figure). They are printed. Later
  analysis must treat per-trade gains for them as unproven.
- **Statements are parsed on every `reconcile` run**, not stored. A handful of PDFs, parsed in
  seconds; revisit if statements grow to many.
- **`reconcile.py` (the top-level glue) calls `gibbon_finance.modules.ing` directly**, like `importer.py`
  does — no module registry yet (see `modules/ARCHITECTURE.md`).
