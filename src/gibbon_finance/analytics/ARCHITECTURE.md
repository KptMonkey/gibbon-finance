# analytics

## Purpose
`analytics` turns statements and the ledger into the figures the dashboard shows: value and cost
over time, holdings with gain, a distribution with an "Other" row, and the total realised gain.
The returns can be asked for a scope (a set of ISINs), a strategy is compared with its target
weights, and its value is split by country and sector from the typed-in fund data.

It is pure: functions over `core` and `ledger` types in, dataclasses out. No file I/O, no network,
no rounding. Reading the files is `gibbon_finance.dashboard`'s job, and rounding for display is the API's.

It is not responsible for deciding whether the numbers are right. That is `reconcile`. The
dashboard shows the reconcile verdict next to every figure from here.

## Interface
`portfolio.py`:
- `is_complete(statement, isins=None) -> bool`: every position (of `isins`) prints a market value.
- `trusted_cost(ledger_at_date, statement, isins=None) -> Decimal | None`: the open-lot cost of
  the ledger, or `None` when a sell is uncovered or a quantity differs from the statement
  (reconcile's `check_statement`, at the printed precision). With `isins`, only those count.
- `value_history(events, adjustments, statements, isins=None, ledger_at=None) ->
  ValueHistory(points, skipped)` (`ledger_at`, from `ledger.fifo.ledger_cache`, shares ledgers):
  one `ValuePoint(date, market_value, cost)` per complete statement. `cost` is `trusted_cost` of
  `build_ledger(as_of=statement.date)`, so it can be `None`. `skipped` counts the rest. With
  `isins`, completeness, value and cost cover those ISINs, and statements before their first cash
  flow are neither points nor skips.
- `holdings(statement, ledger_at_date) -> list[Holding]`: the statement's positions with `cost`,
  `gain`, `gain_pct` and `weight_pct`, largest value first, a position without a value last. A
  position gets `cost`, `gain` and `gain_pct` of `None` when its ISIN has an `Uncovered` sell or
  its ledger quantity differs from the statement's printed quantity.
- `Slice(label, value, weight_pct, kind="item", count=None)`: `kind` (`SliceKind`) is `item`,
  `unclassified`, `other` or `no_data`, so a reader never has to parse a label. `distribution`
  marks its rest row `other` with `count`, `by_attribute` marks `Unclassified`, `look_through`
  marks `No data` and `Other`.
- `distribution(rows, top_n=10) -> list[Slice]`: `rows` are `(label, value)`. The top `top_n` by
  value, then one `Other (n)` row for the rest. Weights are of the total.
- `realised_total(ledger) -> Decimal | None`: the sum of `disposal.gain`, before tax; `None` when
  a sell is uncovered.

`market.py`:
- `current_holdings(ledger_now, ledger_at_statement, securities, prices, statement) ->
  list[MarketHolding]`: what is held now. Each holding has `market_value`, `value_source`
  (`"price"`, `"statement"` or `None`), `value_date`, the `statement_value` for comparison, and
  `cost`, `gain`, `gain_pct`, `weight_pct`.
- `by_attribute(holdings, securities, attribute, top_n=10) -> list[Slice]`: the value split by
  `sector`, `region`, `asset_class` or `currency` of the securities map. Empty or unmapped is
  `Unclassified`.
- `estimated_dividends(events, adjustments, securities, dividends) -> DividendSummary(total,
  per_year, not_converted_count, uncertain_count)`.

- `dividend_flows(events, adjustments, securities, dividends) -> (list[DividendFlow], not_converted,
  uncertain)`: one `DividendFlow(date=ex_date, isin, amount)` per counted dividend. If the map
  has rows for an old and a new ISIN with the same ticker, only the new row counts.
  `estimated_dividends` is `summarise_dividends` over it, and so is the dashboard.
- `isins_without_dividend_data(events, adjustments, securities, dividends, isins=None) -> int`:
  ISINs (of `isins`) in the
  events or opening lots that belong to no map row with a ticker whose dividends were fetched
  (a key in `dividends`; an empty list is fetched, no dividends paid). Renames follow `lineage`.
  A covered ISIN renamed to one without data counts too, though nothing was traded under it.
- `lineage(adjustments, isin) -> set[str]`: the ISIN and every ISIN it was renamed from.
- `dividend_sources(adjustments, securities, dividends) -> list[DividendSource(isin, family,
  points)]`: the map rows with fetched dividend data, one per ticker of a renamed security.
  `dividend_flows` and `lot_dividends` both start from it.
- `lot_dividends(sources, adjustments, isin, qty, start, end, qty_date=None, after_line=None) ->
  list[DividendFlow] | None`: the gross dividends of one lot, acquired under `isin` on `start`
  and held to `end`. `qty` counts every split and rename up to `qty_date` (default `end`); they
  are undone for each ex-date. `None` when an ISIN the lot was held under has no source, or one of
  its dividends was not paid in EUR. **Same-day rule:** the ledger applies a day's adjustments, in
  file order, before that day's trades. So a lot from a trade gets none of the adjustments dated
  `start`. A lot from an `opening_lot` (`after_line`: its line, from 1) gets the ones dated
  `start` on a later line, and none on an earlier line. `trades._origins` supplies the line.

`performance.py`:
- `xirr(flows) -> Decimal | None`: the yearly rate at which the dated flows net to zero.
- `performance(points, flows, dividends, holdings, adjustments, uncovered, missing_isins,
  uncertain_count) -> Performance | None`: `Returns` (`xirr_pct`, `twr_pct`, `twr_pa_pct`,
  `per_year`, `per_position`) with and without the estimated dividends, the dividend effect in
  percentage points, `as_of`, `start`, `periods`, `longest_period_days` and `twr_index`
  (`IndexPoint(date, with_dividends, without_dividends)`: 100 the day before the first flow, then
  linked per period, `None` from the first period without a return). `None` without flows or
  valuation points. `percent(rate)` turns a rate into a percentage.

`scope.py`:
- `Scope(id, kind, label, isins, unclassified_count)`: `kind` is `depot`, `no_stocks` or
  `strategy`; `isins` is `None` for the whole depot.
- `scopes(strategies, securities, adjustments, known) -> list[Scope]`: `depot`, `no-stocks`, then
  `strategy:<id>` per strategy. `known_isins(events, adjustments)` gives `known`.

`exposure.py`:
- `look_through(holdings, funds, kind, top_n=7) -> ExposureView(slices, oldest_as_of,
  covered_pct, missing_isins)`, `kind` being `countries` or `sectors`. Each holding's value times
  each share of its fund. The slices are the named ones (largest first), then `No data` (holdings
  whose fund has no list of this kind), then `Other` (what is not listed, a share called "Other",
  and the smallest named ones). At most 8 slices. Names match without regard to case. A holding
  without a value is left out.

`strategy.py`:
- `status(strategy, holdings, names=None) -> StrategyStatus(total, band_pp, members,
  needs_rebalancing, unavailable)`, one `MemberStatus` per member. `unavailable` is `no_value` (a
  held member has no value) or `empty` (nothing held); there is then no plan.
- `buy_plan(status, amount)`, `sell_plan(status, ledger_now, amount=0) -> Plan(trades, cash_in,
  cash_out)`, each `Trade(isin, name, side, amount, after_pct, realised_gain)`. The amount is
  taken to the cent and every trade is in whole cents: buys minus sells equal it exactly.
- `cash_needed(status) -> (to_band, exact)`: what buying alone needs.

`trades.py`:
- `realised_trades(events, ledger, data=NO_DIVIDENDS) -> (list[TradeRow], excluded_uncovered)`
  and `open_trades(holdings, ledger_now, events=(), data=NO_DIVIDENDS) -> list[TradeRow]`: one row per sell, or per open position
  with a value and a trusted cost. An open row is skipped when the holding's quantity or cost
  differs from the ledger position, or a lot is dated after the value date: the lots would not
  be the ones the value is for (the statement view with a newer trade, or a price older than a
  trade).
- `rank(rows, measure, n=5, with_dividends=False) -> Ranking(best, worst, unranked)` and
  `trades(events, ledger_now, holdings, data=NO_DIVIDENDS) -> Trades`: realised and open rows,
  each ranked by `absolute`, `pct` and `annualised`. `DividendData(adjustments, sources)` gives
  every row `dividends`, `gain_with_dividends`, `gain_pct_with_dividends` and
  `annualised_pct_with_dividends`, and `Trades` the rankings `realised_with_dividends` and
  `open_with_dividends` (`None` when no row has a dividend figure) and the counts
  `*_without_dividend_data`.

`benchmark.py`:
- `simulate(flows, prices, dividends, as_of) -> Simulation | Unavailable`: runs the user's cash
  flows through a benchmark's closes. `Simulation` has `units_by_day` (`units_on(day)`), the
  simulated `flows`, the benchmark's `dividend_flows` (`None` without usable dividend data) and
  `clamped_sells` and `withdrawal_shortfall`. `Unavailable.code` is `no_prices`, `not_eur`,
  `starts_late`, `ends_early` or `has_gap`.
  `price_on_or_before(prices, day)` is the close lookup.
- `compare(benchmarks, prices_by_ticker, dividends_by_ticker, performance, points, flows,
  dividend_flows) -> Comparison | None`: per benchmark a `BenchmarkResult` with `final_value`, the
  `series` on the dates of `Comparison.mine_series`, and a `Variant` with and without dividends
  (`xirr_pct`, `mine_xirr_pct`, `xirr_diff_pp`, `total`, `mine_total`, `total_diff`). `None`
  without a `performance` or without benchmarks. The user's XIRR is read from `performance`.

`goal.py`:
- `project(goal, as_of, value, performance) -> Projection`: the depot value grown month by month
  in three `scenarios` (`pessimistic`, `base`, `optimistic`). Each has `rate_pct`,
  `held_at_base` (its half's average was beyond a typed base, so the base is used), yearly `points`
  (`ScenarioPoint(date, value, real_value)`), `reach_date`, `value_at_target`, `on_time` and the
  `_real` twins of the three (today's money; `None` without `goal.inflation_pct`).
  `Projection.unavailable` is `few_years` (fewer than two full years) and then `scenarios` is
  empty. `rate_source` is `typed` or `years`; `years_used`, `lower_years` and `upper_years` name
  the calendar years the rates come from.
- `progress(goal, value) -> GoalProgress`: `progress_pct`, `reached`, and the picture of the value:
  `image_count`, `image_index`, `image` (the file name) and `next_image_amount`. The three are
  `None` without pictures; `next_image_amount` also once the last one shows, and with one picture.
- `cagr(rates_pct)` is the compound average yearly rate; `add_months(day, n)` clamps to the last
  day of the month.

Called by: `gibbon_finance.dashboard.load`.

## How it works
1. `value_history` walks the statements by date. For each complete one it builds the ledger as of
   that date and sums the open lots' cost. The market value is the sum of the printed values.
2. `holdings` matches each statement position to the ledger position of the same ISIN. Gain is the
   printed value minus the ledger cost; the percentage is of that cost.
3. `current_holdings` lists the ISINs in the ledger now, plus statement positions the ledger lacks,
   minus positions sold since the statement. The value is `qty` times the latest EUR close of the
   ISIN's ticker. A price older than the statement loses to the statement's printed value, which
   is used only if the quantity is unchanged since (reconcile's rule, at the printed precision).
   With no usable price and no usable statement value it is `None`. Cost follows the rules of
   `holdings`.
4. `estimated_dividends` takes each cached dividend of a mapped ticker, builds the ledger as of
   the day before the ex-date, and adds `qty x amount x split factor`. The quantity is summed over
   the ISIN's lineage (every ISIN it was renamed from by an `isin_change`). The factor is the
   product of the `split` ratios dated after the ex-date, for any ISIN of the lineage. A dividend
   after an uncovered sell of the lineage is counted in `uncertain_count`.
5. `distribution` sorts by value (ties by label), cuts at `top_n`, and sums the rest.
6. `performance` puts a virtual empty depot the day before the first cash flow, then the valuation
   points (the complete statements and the "today" price point). The TWR of each period between
   two points is a Modified Dietz return; the periods are linked. The XIRR solves the flows, the
   dividends and the last value together. A year runs between the points in the last week of
   December. Each figure is computed twice, with and without the dividend flows.
7. `trades` takes each disposal (and its taken lots) or each open holding (and its open lots),
   computes the gain, the gain %, the holding time (cost-weighted) and, from a year on, the XIRR
   of the lots against the proceeds or the value. `lot_dividends` adds what each lot was paid
   while held (a sold lot up to the sell date, an open one up to the value date); each payout is
   also a flow on its ex-date for the XIRR. `rank` sorts by one measure.
8. `simulate` takes the user's flows up to `as_of` in date order. A buy of `A` at the close `p`
   buys `A / p` units; a sell of `A` sells `A / p` units, at most the units held, and receives
   `units sold x p`. Each benchmark dividend is `units held before that day's flows x amount`,
   a positive flow on the ex-date. `compare` adds the final value (`units x close`), solves the
   XIRR of the simulated flows (and dividends) with `performance.xirr`, and sets it beside the
   user's own figures from `Performance`.
9. `project` takes the full calendar years of `Performance.without_dividends.per_year` (not
   partial, a trusted TWR, starting on a point dated 24-31 December of the year before). The base
   rate is `goal.rate_pct` or the `cagr` of all of them. The years are sorted by TWR and cut in
   halves; the pessimistic rate is the `cagr` of the lower half and the optimistic rate the
   `cagr` of the upper half, each kept on its side of the base. For each rate the value grows by
   the monthly factor `(1 + r)^(1/12)` and then `goal.monthly` is added, for up to 600 months. A
   value never goes above 1e20: a case from a very high year would pass 26 digits, which the API
   cannot round, and the target is far below the ceiling. The first month at or above the target is the reach date. `progress` compares the value with the
   target. With N >= 2 pictures, number `i` (from 0) shows from `i / (N - 1)` of the target:
   `i = floor(value x (N - 1) / target)`, kept between 0 and N - 1.

10. A scope is not a second calculation. The caller filters the flows, dividends, holdings,
   uncovered sells and the value history to the scope's ISINs and calls the same functions.
11. `status` takes each member's current value (0 when not held) and compares its share with the
   target. `buy_plan` splits the new money over the underweight members in proportion to their
   gaps to `target x (total + amount)`. `cash_needed` gives `exact = max(value / weight) - total`
   and finds `to_band` by bisection over whole cents. `sell_plan` is `target x (total + amount) -
   value` per member; a sale's gain takes the oldest open lots at the holding's value per unit,
   with `ledger.fifo.consume`, the rule of a real sale. Each plan's trades are rounded down to
   cents and the cents left over go to the largest remainders. `cash_needed` tests the band with
   those rounded buys.

## Decisions and reasons
- **A map row speaks for the ISINs it was renamed from** in `scopes`, so a renamed stock stays out
  of "without single stocks" and a renamed member keeps its history. An ISIN that nothing
  classifies stays in and is counted: unknown is not a stock.
- **A period with nothing held and nothing happening returns 0.** A strategy that was sold out
  would otherwise lose its whole return. A period with money in it and no positive base still has
  none.
- **The band edge is compared by cross-multiplication,** so a share exactly on the edge is inside
  and no rounded division decides it. Outside means `|actual - target| > band`.
- **Buying never has money left over.** The gaps to the new targets add up to at least the amount,
  because the overweight members cannot give any back.
- **Rebalancing figures are before fees and tax,** and use today's quantities. Without cached
  prices a member traded since the statement has no value (`no_value`): a statement value is never
  scaled to another quantity.
- **Value comes from the statement, not from a price feed.** Every figure traces to a PDF and
  needs no network. The cost is that the value is as old as the newest statement; the dashboard
  prints that date.
- **Exact `Decimal`, no rounding here.** One place rounds (`Cents` in `api/models.py`), so two views of a
  number cannot disagree by a cent. The one exception is a plan's trades: rounded one by one they
  could spend more than the amount, so `strategy.py` rounds them together.
- **Unknown cost stays unknown, all the way up.** An uncovered sell, or a ledger quantity that
  differs from the statement, makes the cost too low or too high, so a gain computed from it would
  be made up. The holding, the history point, the summary and the realised total become `None`;
  the UI shows "–" and drops that point from the cost line. The health counts show the cause.
  Rejected: relying on the critical banner alone, because the hero would still print a number.
- **An incomplete statement is skipped, not zero-filled.** A missing market value would show a
  false dip in the chart. The skipped count is shown.
- **A statement value is never reused for a different quantity.** A position bought after the
  statement and without a price shows no value rather than a stale one. It is still listed.
- **The newer source wins.** A price dated before the newest statement does not override the
  statement's value (a cache fetched in March must not beat a June statement). Rejected: "a price
  always wins", which was the first plan wording.
- **Prices in another currency are unusable, not converted.** The position falls back to its
  statement value. A dividend in another currency is counted in `not_converted_count` and left
  out of the total.
- **Dividends are an estimate from the ledger and the cache, not events.** `build_ledger` still
  raises on a `DIVIDEND` event. The amounts are gross; withholding tax is unknown.
- **The split factor multiplies the amount.** Yahoo's dividends are adjusted for later splits
  (iteration 4 spike) and our quantity is not, so quantity times amount alone would understate.
- **`Other (n)` is made here, not in the UI.** The UI does no arithmetic. The label says how many
  rows it hides, and `count` carries the same number for a translated label.
- **TWR is Modified Dietz between valuation points, linked.** Values exist only at statement dates
  (and today), so a daily TWR is not possible without a EUR price for every ISIN ever held. For a
  period of `T` days a flow on day `t` has weight `(T - t) / T`. `R = (V_end + dividends -
  V_start - flows) / (V_start + weighted flows)`. It is an estimate; the card shows the longest
  period. A period with a base of zero or less makes the TWR `None`. So does a period with
  `R < -1`: nothing loses more than everything, and two negative factors would link to a gain.
- **XIRR is a float bisection.** The rate is a ratio, not money, and `Decimal` fractional powers
  would make one request take seconds. The range starts at `-0.9999 .. 10` and the upper end grows
  tenfold up to `1e9` while there is no sign change, so a gain over a few days (thousands of
  percent a year) is found. No sign change, or no positive and negative flow, gives `None`. With several sign changes in the flows one root
  is returned.
- **Everything is before tax.** Sells are `gross - fee`, buys include fees, dividends are gross,
  the last value is pre-tax. A post-tax sell would mix bases.
- **Returns are annualised only from 365 days.** A three-week trade would otherwise top the
  ranking. Per-year returns are period returns and need no rule.
- **The trust rule is the same as for cost.** The depot XIRR is `None` with an uncovered sell or an
  untrusted last point. A TWR is `None` if any point it uses has no trusted cost. A position
  figure is `None` if its cost is `None`.
- **Dividends use the ex-date.** The pay date is not in the cache.
- **A trade with unknown dividends ranks by its price gain** (user, 2026-12-08). `dividends` is
  then `None`, so it is not mistaken for zero. Rejected: leaving it out of the rankings with
  dividends, because sold securities often have no ticker and the lists would be nearly empty.
  Unknown means: no data, a payout in another currency while the lot was held, or an uncovered
  sell of the security.
- **A benchmark sell is cut down to the units held.** A real investor cannot sell units they do
  not have. Negative units would be a short position nobody holds. The clamp changes the cash
  flow, so the XIRR stays a true XIRR of what could happen; `clamped_sells` says how often.
- **Capped withdrawals count for the user.** The totals leave withdrawals out on both sides. A
  clamped sell pays the benchmark less than the user, so `withdrawal_shortfall` (the user's sell
  amounts minus the simulated ones) is added to `total_diff`. Without it, 1,000 in and 2,000 out
  against a flat benchmark would show a difference of 0.
- **Benchmark dividends are cash flows, not reinvested.** The user's dividends are cash flows on
  the ex-date, so both sides treat them the same way and the € difference does not mix two
  things. A distributing ETF's payouts are gross. An empty dividend list (accumulating ETF, stock
  that pays nothing) makes "with" equal "without". The chart lines are the value of the units,
  without the payouts.
- **A flow takes the close on its date, else the last one before it, at most 7 days old.**
  Before the first close, the first close within 7 days. Seven days covers a weekend and a long
  holiday; a younger ticker is `starts_late` rather than silently dropping the first flows.
  Prices that end more than 7 days before `as_of` are `ends_early`. A longer hole inside the
  cache at a flow or a valuation date is `has_gap`: a months-old close is not a price. The value
  on `as_of` never uses a later close.
- **A benchmark must be quoted in EUR.** Any other currency among its prices is `not_eur`; a
  non-EUR dividend only removes the "with dividends" variant. No FX, like the holdings.
- **The projection uses full years without dividends.** A short first year or the running year is
  not a yearly return. Fetched dividends leave the depot as cash, so projecting the "with
  dividends" years would project payouts into the depot value.
- **Compound average, not the plain mean.** The geometric mean reproduces the past growth; the
  plain mean overstates it (+20 % and -10 % is 3.9 % a year, not 5 %).
- **The band is the worse and the better half of the years.** With an odd count the middle year is
  in neither half. The edges are averages, not extreme years. A typed `rate_pct` stays inside the
  band: the pessimistic rate is at most the base, the optimistic rate at least the base. A case
  moved this way is marked `held_at_base`, so the card does not call it an average of those years.
- **Monthly steps, growth first.** `V(k+1) = V(k) x f + monthly`: the contribution arrives at the
  month end and earns nothing that month. One fractional power per case keeps `Decimal` fast.
- **N pictures make N - 1 steps.** The first picture shows from nothing and the last one only when
  the target is reached, the same `value >= target` as `reached`. Exactly on a threshold the new
  picture shows. The pictures swap; nothing is uncovered or blended.
- **The target date has passed when it is before `as_of`.** A date later this month is not passed.
- **Both sides use one `as_of`.** The user's final value is the valuation point dated
  `Performance.as_of`, and the benchmark is valued on the same date. Under 365 days from the
  first flow the XIRR is `None` on both sides, the values are still given.

## Invariants and gotchas
- `realised_total` and `trusted_cost` already check `ledger.uncovered`. A new figure built on the
  ledger must do the same.
- A statement is picked by `is_complete`, never by date alone: two statements can share a date.
- `value_history` needs one ledger per statement. The dashboard shares them within a request
  through `ledger_at`; if that stops being cheap, build the ledger once and snapshot it.
- Weights are exact fractions and may not sum to exactly 100 after the API rounds each one.
- The analytics package may import `core`, `ledger`, the types of `market` (`Security`,
  `Benchmark`, `PricePoint`, `DividendPoint`) and the `Goal` type of `goals`. It calls none of
  their file functions.
- `performance` and `trades` check `ledger.uncovered` themselves (`trades` leaves out an uncovered
  sell and counts it).
- `by_attribute` folds the smallest groups into `Other (n)` past `top_n`, `Unclassified` included.

- **Exposure has one `Other` and never hides a gap.** It does not use `distribution`: that would
  put an `Other (n)` row beside the funds' own `Other`, and could fold `No data` away.
- `scope.py` and `strategy.py` do no rounding either; the rounded trades of a plan may differ from
  the typed amount by a cent.

## How to extend
- **A new scope:** return it from `scopes` with its set of ISINs. Nothing else changes.
- **A new figure:** add a pure function here with a hand-computed test in
  `tests/test_analytics_portfolio.py`, add the field to `dashboard.py` and the API model, run
  `just types`, then add a card in `web/src/lib/cards/`.
- **A new distribution (sector, region):** `distribution` already takes `(label, value)` rows.
  Group the holdings by the attribute before calling it.

## Known gaps
- `to_band` is found by bisection, which needs "a larger amount never falls out of the band again".
  That holds with one overweight member. With several overweight and several underweight members it
  could fail in a contrived case: the result is then still inside the band, but may not be the
  smallest such amount.
- Each scope's `twr_index` starts on its own first date, so scopes of different age are not
  compared over the same time.
- No daily history: the value chart has one point per statement.
- TWR is between statement dates, not daily. A long first period (events long before the first
  statement) makes it rough there.
- Dividends of securities that were sold and have no ticker in the map are not counted;
  `dividends_missing_isins` says how many.
- The returns end on the "today" point only when every position is valued at a price dated on or
  after the last trade or adjustment, and those prices are at most 7 days apart. Otherwise they
  end on the newest statement, because a mix (a statement value for one position, fresh prices
  for the rest, or a price older than a trade) does not match the flows up to that date. A few
  ticker-less holdings therefore keep the returns on the statement date. Prices of different
  tickers can still differ by up to 7 days.
- Two ISINs of one security with **different** tickers in the map can both report the dividends
  from before the rename, and then both are counted.
- A position's XIRR is `None` if it had a trade after its value date. Dividends after it are
  left out.
- Dividend data counts as present only for tickers whose dividend file exists. Dividends in
  another currency are not counted (the card says how many); when no dividend is usable there is
  no "with dividends" variant.
- XIRR may have several roots for unusual flow patterns; bisection returns one.
- Hand-entered opening lots (dates and costs) feed XIRR and the annualised measure. A row can carry an
  assumed cost, tagged `TODO`.
- A year needs a valuation point in its last week of December. A statement dated in January leaves
  that year with no figures.
- A split dated on the ex-date itself is treated as later than it (`>` not `>=`); unchecked
  against Yahoo.
- A ranking with dividends mixes rows with and without a dividend figure. The card says how many
  have none.
- `uncertain_count` says a quantity rests on an uncovered sell; the total is still shown and may
  be too low.
- The "today" chart point from prices is made in `dashboard.py`, and only when every position has a
  value.
- No FX. See `market/ARCHITECTURE.md`.
- A benchmark is compared by XIRR and final value only. There is no TWR comparison and no chart
  over a different period.
- A benchmark younger than the first flow is `starts_late`. The first flow is often a hand-entered
  opening lot, so this can happen on real data; pick an older ticker.
- The simulation does not know fees, spreads or taxes of the benchmark. The user's figures
  include their fees, the benchmark's do not.
- The projection is an extrapolation of a few years. With two or three full years each half of the
  band is one year again. The card says so and names the years.
- The monthly contribution is typed in `goal.json`, not detected from savings plans.
- The projection starts from the hero value. Positions without a value make it, and the
  progress, too low (the card says so).
- A `Decimal` power carries tiny errors, so a value can land a hair under the target in the month
  it should reach it. The result is at most one month late.
