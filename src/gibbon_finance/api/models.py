import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from gibbon_finance.core.checks import Check

CENT = Decimal("0.01")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


# Money, a percentage or percentage points of a response: rounded here, and only here.
Cents = Annotated[Decimal, AfterValidator(_cents)]


class ImportFailure(BaseModel):
    """One file the import could not read. The message says which check or field."""

    model_config = ConfigDict(extra="forbid")

    file: str
    error: str
    message: str


class ImportResponse(BaseModel):
    """What the Import button did: the PDF import, the securities rows and the price fetch."""

    model_config = ConfigDict(extra="forbid")

    files: int
    parsed: int
    failed: int
    added: int
    unchanged: int
    failures: list[ImportFailure]
    securities_added: int
    # None: the securities step did not run or failed.
    securities_without_ticker: int | None
    securities_error: str | None
    prices_status: Literal["fetched", "import_failed", "no_events", "disabled", "error"]
    prices_ok: int
    prices_failed: list[str]  # tickers only
    prices_error: str | None


class ApiError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal[
        "invalid_file",
        "unsupported_document",
        "parse_error",
        "checksum_mismatch",
        "data_error",
        "invalid_config",
        "not_found",
        "forbidden",
    ]
    message: str
    checks: list[Check] = Field(default_factory=list)


class Summary(BaseModel):
    """The current value. Money is rounded to cents by the API, not by analytics."""

    model_config = ConfigDict(extra="forbid")

    # The date of the value: the newest price or statement value used.
    as_of: datetime.date
    statement_date: datetime.date
    market_value: Cents
    # Null cost and gain: the cost cannot be trusted. Null realised: a sell is uncovered.
    cost: Cents | None
    gain: Cents | None
    gain_pct: Cents | None
    realised: Cents | None
    positions: int
    statements_skipped: int
    # Positions valued at a market price, and positions with no value at all (not in market_value).
    positions_priced: int
    positions_unvalued: int
    # The oldest price used, so one stale ticker is visible. prices_stale: it is over 7 days old.
    price_date: datetime.date | None
    prices_stale: bool


class ValuePoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: datetime.date
    market_value: Cents
    cost: Cents | None


class HoldingRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isin: str
    name: str
    qty: Decimal
    cost: Cents | None
    market_value: Cents | None
    value_source: Literal["price", "statement"] | None
    value_date: datetime.date | None
    # What the newest statement printed, to compare with a price.
    statement_value: Cents | None
    gain: Cents | None
    gain_pct: Cents | None
    weight_pct: Cents | None
    # The strategy this position is a member of.
    strategy_id: str | None


class DistributionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    value: Cents
    weight_pct: Cents
    # `item` is a row of its own. The UI translates the others and never reads their label.
    kind: Literal["item", "unclassified", "other", "no_data"]
    # How many rows an "Other (n)" row holds. Null for every other row.
    count: int | None


class Distribution(BaseModel):
    """The value split by position, by the attributes of the securities map (an empty cell is
    `Unclassified`) and by strategy (a strategy is one row; empty without strategies)."""

    model_config = ConfigDict(extra="forbid")

    position: list[DistributionRow]
    sector: list[DistributionRow]
    region: list[DistributionRow]
    asset_class: list[DistributionRow]
    currency: list[DistributionRow]
    strategy: list[DistributionRow]


class DividendYear(BaseModel):
    model_config = ConfigDict(extra="forbid")

    year: int
    amount: Cents


class Dividends(BaseModel):
    """A gross estimate in EUR: withholding tax is unknown. Dividends in another currency are
    counted in `not_converted_count` and left out."""

    model_config = ConfigDict(extra="forbid")

    total: Cents
    per_year: list[DividendYear]
    not_converted_count: int
    # Dividends whose quantity is uncertain (a sell had no matching buy): the total may be too low.
    uncertain_count: int


class YearReturn(BaseModel):
    """One calendar year. `start` and `end` are the valuation points it runs between; both are
    null, and so are the returns, when the year has no such point. Returns are not annualised."""

    model_config = ConfigDict(extra="forbid")

    year: int
    start: datetime.date | None
    end: datetime.date | None
    # The year runs to the last valuation point because it has not ended.
    partial: bool
    mwr_pct: Cents | None
    twr_pct: Cents | None


class PositionReturn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isin: str
    name: str
    # Per year; null under a year of history or without a trusted cost.
    xirr_pct: Cents | None


class Returns(BaseModel):
    """XIRR (per year) and TWR (cumulative, and per year) of the depot, before tax."""

    model_config = ConfigDict(extra="forbid")

    xirr_pct: Cents | None
    twr_pct: Cents | None
    twr_pa_pct: Cents | None
    per_year: list[YearReturn]
    per_position: list[PositionReturn]


class IndexPoint(BaseModel):
    """The time-weighted return as an index that starts at 100; null from the first period
    without a return."""

    model_config = ConfigDict(extra="forbid")

    date: datetime.date
    with_dividends: Cents | None
    without_dividends: Cents | None


class Performance(BaseModel):
    """Returns with and without the estimated dividends. `with_dividends` is null when the cache
    holds no dividends. The effects are in percentage points, with minus without."""

    model_config = ConfigDict(extra="forbid")

    as_of: datetime.date
    start: datetime.date
    # TWR is linked from this many periods between valuation dates; the longest is given in days.
    periods: int
    longest_period_days: int
    with_dividends: Returns | None
    without_dividends: Returns
    dividend_effect_xirr_pp: Cents | None
    dividend_effect_twr_pp: Cents | None
    # Securities held once that have no ticker in the map, so their dividends are not counted.
    dividends_missing_isins: int
    dividends_uncertain_count: int
    twr_index: list[IndexPoint]


class TradeRow(BaseModel):
    """A sell (realised) or an open position (unrealised). `value` is the proceeds or the market
    value. `annualised_pct` is null under a year of holding. `verified` is null for open rows.
    `dividends` is a gross estimate, null when unknown; the with-dividends figures then count the
    price gain only."""

    model_config = ConfigDict(extra="forbid")

    id: str
    isin: str
    name: str
    date: datetime.date
    cost: Cents
    value: Cents
    gain: Cents
    gain_pct: Cents | None
    annualised_pct: Cents | None
    held_days: int
    verified: bool | None
    dividends: Cents | None
    gain_with_dividends: Cents
    gain_pct_with_dividends: Cents | None
    annualised_pct_with_dividends: Cents | None


class Ranking(BaseModel):
    model_config = ConfigDict(extra="forbid")

    best: list[TradeRow]
    # Worst first. No row is in both lists.
    worst: list[TradeRow]
    # Rows with no figure for this measure.
    unranked: int


class Rankings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    absolute: Ranking
    pct: Ranking
    annualised: Ranking


class Trades(BaseModel):
    model_config = ConfigDict(extra="forbid")

    realised: Rankings
    open: Rankings
    realised_count: int
    # Sells with no lots to take from; they have no cost and are not ranked.
    excluded_uncovered: int
    # Null when no row has a dividend figure.
    realised_with_dividends: Rankings | None
    open_with_dividends: Rankings | None
    # Rows whose dividends are unknown.
    realised_without_dividend_data: int
    open_without_dividend_data: int


class SeriesPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: datetime.date
    value: Cents


class BenchmarkVariant(BaseModel):
    """The user against one benchmark, with or without dividends. A positive difference means the
    user is ahead. `mine_*` and the differences are null when the user's side has no figure."""

    model_config = ConfigDict(extra="forbid")

    # Per year; null under a year of history.
    xirr_pct: Cents | None
    mine_xirr_pct: Cents | None
    # The user's XIRR minus the benchmark's, in percentage points.
    xirr_diff_pp: Cents | None
    # The final value, plus the dividends received in the "with" variant.
    total: Cents
    mine_total: Cents | None
    total_diff: Cents | None


class BenchmarkResult(BaseModel):
    """One benchmark. `unavailable` is why it could not be simulated (`no_prices`, `not_eur`,
    `starts_late`, `ends_early` or `has_gap`); the figures are then empty. `with_dividends` is
    null when the benchmark has no usable dividend data."""

    model_config = ConfigDict(extra="forbid")

    ticker: str
    label: str
    unavailable: Literal["no_prices", "not_eur", "starts_late", "ends_early", "has_gap"] | None
    final_value: Cents | None
    # Sells larger than the simulated holding, cut down to it.
    clamped_sells: int
    # What the user took out in those sells that the benchmark could not; part of `total_diff`.
    withdrawal_shortfall: Cents
    # The benchmark's value on the dates of `Comparison.mine_series`.
    series: list[SeriesPoint]
    with_dividends: BenchmarkVariant | None
    without_dividends: BenchmarkVariant | None


class Comparison(BaseModel):
    """The user's cash flows, on the same days, in each benchmark. Before tax."""

    model_config = ConfigDict(extra="forbid")

    as_of: datetime.date
    start: datetime.date
    mine_value: Cents
    mine_series: list[SeriesPoint]
    benchmarks: list[BenchmarkResult]


class Health(BaseModel):
    """Counts from the reconcile run. `verdict` says whether the numbers can be trusted."""

    model_config = ConfigDict(extra="forbid")

    verdict: Literal["passed", "failed", "no_evidence"]
    # Why nothing could be checked. The UI has the text.
    reason: Literal["no_events", "no_statements", "no_positions_compared", "no_ing_figure"] | None
    sells: int
    sells_exact: int
    sells_tolerance: int
    sells_mismatched: int
    sells_unverified: int
    sells_uncovered: int
    statements: int
    positions_matched: int
    positions_mismatched: int


class Goal(BaseModel):
    """Where the depot value stands against the goal, and the user's picture that goes with it."""

    model_config = ConfigDict(extra="forbid")

    target: Cents
    target_date: datetime.date | None
    # The value as a share of the target; not capped at 100.
    progress_pct: Cents
    reached: bool
    image_count: int
    # 0-based, and the picture's file name. Null only without pictures.
    image_index: int | None
    image: str | None
    # The value from which the next picture shows; null when there is no next one.
    next_image_amount: Cents | None


class ProjectionPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: datetime.date
    value: Cents
    # In today's money; null without an inflation rate.
    real_value: Cents | None


class ProjectionScenario(BaseModel):
    """One case. Reach dates are null when the target is not reached within 50 years; the value
    at the target date and `on_time` are null without a target date or after it has passed. The
    `_real` figures are in today's money and null without an inflation rate."""

    model_config = ConfigDict(extra="forbid")

    name: Literal["pessimistic", "base", "optimistic"]
    rate_pct: Cents
    # The half's own average was beyond a typed base, so `rate_pct` is the base rate.
    held_at_base: bool
    points: list[ProjectionPoint]
    reach_date: datetime.date | None
    reach_date_real: datetime.date | None
    value_at_target: Cents | None
    value_at_target_real: Cents | None
    on_time: bool | None
    on_time_real: bool | None


class Projection(BaseModel):
    """The depot value grown forward in three cases, from the user's own full calendar years.
    An extrapolation, not a forecast, before tax. `unavailable` is `few_years` when there are
    fewer than two full years; there are then no scenarios."""

    model_config = ConfigDict(extra="forbid")

    as_of: datetime.date
    start_value: Cents
    unavailable: Literal["few_years"] | None
    rate_source: Literal["typed", "years"] | None
    years_used: list[int]
    lower_years: list[int]
    upper_years: list[int]
    monthly: Cents
    horizon_years: int
    inflation_pct: Cents | None
    target: Cents
    target_date: datetime.date | None
    target_date_passed: bool
    scenarios: list[ProjectionScenario]


class ScopeInfo(BaseModel):
    """A set of positions the returns can be asked for."""

    model_config = ConfigDict(extra="forbid")

    # "depot", "no-stocks" or "strategy:<id>".
    id: str
    kind: Literal["depot", "no_stocks", "strategy"]
    label: str
    # "no_stocks" only: ISINs kept in because nothing says what they are.
    unclassified_count: int


class StrategyMember(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isin: str
    target_pct: Decimal


class StrategyDefinition(BaseModel):
    """A strategy as the file holds it."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    band_pp: Decimal
    members: list[StrategyMember]


class StrategiesRequest(BaseModel):
    """The body of `PUT /api/strategies`: every strategy, replacing the file."""

    model_config = ConfigDict(extra="forbid")

    strategies: list[StrategyDefinition]


class Candidate(BaseModel):
    """An ETF the editor offers: held now, or already a member."""

    model_config = ConfigDict(extra="forbid")

    isin: str
    name: str
    held: bool
    member_of: str | None
    # Why a current member cannot stay one. The UI has the text.
    problem: Literal["no_securities_row", "not_etf", "isin_changed"] | None


class StrategiesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategies: list[StrategyDefinition]
    candidates: list[Candidate]
    problems: list[str]


class MemberStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isin: str
    name: str
    # Null when held without a value; "0.00" when not held.
    value: Cents | None
    target_pct: Decimal
    actual_pct: Cents | None
    deviation_pp: Cents | None
    outside_band: bool


class ExposureView(BaseModel):
    """Where some holdings' value is, by country or sector: the named rows, then `No data`, then
    `Other`. `oldest_as_of` is the oldest factsheet date used, `covered_pct` the share of the
    value with data, `missing_count` the holdings without."""

    model_config = ConfigDict(extra="forbid")

    slices: list[DistributionRow]
    oldest_as_of: datetime.date | None
    covered_pct: Cents | None
    missing_count: int


class ExposureShare(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    pct: Decimal


class FundExposure(BaseModel):
    """The typed-in data of one ETF, as in exposure.json."""

    model_config = ConfigDict(extra="forbid")

    isin: str
    as_of: datetime.date
    countries: list[ExposureShare]
    sectors: list[ExposureShare]


class ExposureRequest(BaseModel):
    """The body of `PUT /api/exposure`: every fund, replacing the file."""

    model_config = ConfigDict(extra="forbid")

    funds: list[FundExposure]


class FundCandidate(BaseModel):
    """An ETF the editor offers: held now, or already with data."""

    model_config = ConfigDict(extra="forbid")

    isin: str
    name: str
    held: bool


class ExposureResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    funds: list[FundExposure]
    candidates: list[FundCandidate]
    # The sector names a fund may use.
    sector_names: list[str]


class GoalSettings(BaseModel):
    """The goal as typed, as in goal.json: the body of `PUT /api/goal`."""

    model_config = ConfigDict(extra="forbid")

    target: Decimal
    target_date: datetime.date | None
    rate_pct: Decimal | None
    monthly: Decimal
    years: int
    inflation_pct: Decimal | None
    # Picture names from `POST /api/goal/images`, in display order.
    images: list[str]


class GoalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Null without a goal.json.
    goal: GoalSettings | None


class GoalImageUploaded(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str


class StrategyOverview(BaseModel):
    """A strategy against its targets. `to_band` and `exact` are what buying alone needs to get
    every member inside the band, or onto its target; null when `unavailable`. The value, cost and
    gain are the totals of the held members, as the holdings show them. The members and what
    buying needs rest on what is held today; `valued_from` is the oldest of those values."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    band_pp: Decimal
    market_value: Cents
    weight_pct: Cents | None
    cost: Cents | None
    gain: Cents | None
    gain_pct: Cents | None
    unavailable: Literal["no_value", "empty"] | None
    needs_rebalancing: bool
    valued_from: datetime.date | None
    to_band: Cents | None
    exact: Cents | None
    members: list[MemberStatus]
    countries: ExposureView
    sectors: ExposureView


class PlanTrade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isin: str
    name: str
    side: Literal["buy", "sell", "hold"]
    amount: Cents
    after_pct: Cents
    # Estimated, before fees and tax; only on a sale with a trusted cost.
    realised_gain: Cents | None


class PlanResponse(BaseModel):
    """The trades of a rebalancing. `amount` is the new money; the buys minus the sells equal it.
    Empty when `unavailable`."""

    model_config = ConfigDict(extra="forbid")

    unavailable: Literal["no_value", "empty"] | None
    amount: Cents
    trades: list[PlanTrade]
    cash_in: Cents
    cash_out: Cents


class ScopeResponse(BaseModel):
    """The figures of one scope, computed like the dashboard's on its positions only."""

    model_config = ConfigDict(extra="forbid")

    scope: ScopeInfo
    history: list[ValuePoint]
    performance: Performance | None
    comparison: Comparison | None
    projection: Projection | None
    # The scope's share of today's depot value; the monthly contribution is scaled by it.
    share_pct: Cents | None
    goal_error: str | None
    # Why the comparison is missing: benchmarks.csv or a benchmark's cache file is invalid.
    benchmark_error: str | None


class DashboardResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    empty: bool
    summary: Summary | None
    history: list[ValuePoint]
    holdings: list[HoldingRow]
    distribution: Distribution
    dividends: Dividends | None
    performance: Performance | None
    trades: Trades | None
    comparison: Comparison | None
    goal: Goal | None
    projection: Projection | None
    # Why goal.json could not be used; names keys, never values.
    goal_error: str | None
    # Why the benchmarks could not be used; names the file, line and field, never a value.
    benchmark_error: str | None
    strategies: list[StrategyOverview]
    # Why strategies.json, or a strategy in it, is left out; names positions, never values.
    strategies_error: str | None
    # Why exposure.json is not used.
    exposure_error: str | None
    scopes: list[ScopeInfo]
    health: Health
