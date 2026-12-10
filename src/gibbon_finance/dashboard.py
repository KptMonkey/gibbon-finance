"""Everything the dashboard shows, read from a data folder. I/O and glue; the maths is in
`gibbon_finance.analytics`. A folder holds events.csv, adjustments.csv, raw/ing/auszug/ and,
optionally, securities.csv, benchmarks.csv, goal.json with goal-images/, strategies.json,
exposure.json and market/ (the price cache). The cache is only read here, never written.
Written here: strategies.json, exposure.json and goal.json, by their `save_` functions; saving
the goal also deletes the pictures it no longer lists."""

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property
from pathlib import Path
from typing import Literal

from gibbon_finance.analytics.benchmark import Comparison, compare
from gibbon_finance.analytics.exposure import ExposureView, look_through
from gibbon_finance.analytics.goal import GoalProgress, Projection, progress, project
from gibbon_finance.analytics.market import (
    DividendSummary,
    MarketHolding,
    by_attribute,
    current_holdings,
    dividend_flows,
    dividend_sources,
    isins_without_dividend_data,
    summarise_dividends,
)
from gibbon_finance.analytics.performance import Performance, performance
from gibbon_finance.analytics.portfolio import (
    Holding,
    Slice,
    ValueHistory,
    ValuePoint,
    distribution,
    holdings,
    is_complete,
    realised_total,
    value_history,
)
from gibbon_finance.analytics.scope import DEPOT, Scope, known_isins, scopes
from gibbon_finance.analytics.strategy import (
    Plan,
    StrategyStatus,
    UnavailableCode,
    buy_plan,
    cash_needed,
    sell_plan,
    status,
)
from gibbon_finance.analytics.trades import DividendData, Trades, trades
from gibbon_finance.core.event import Event
from gibbon_finance.core.statement import Statement
from gibbon_finance.exposure.config import ExposureError, Fund, read_exposure, write_exposure
from gibbon_finance.goals.config import Goal, GoalError, read_goal, write_goal
from gibbon_finance.goals.images import UPLOAD_TTL_SECONDS, image_path, prune
from gibbon_finance.inputs import STATEMENTS_FOLDER, load_statements
from gibbon_finance.ledger.adjustments import Adjustment, read_adjustments
from gibbon_finance.ledger.cashflows import cash_flows
from gibbon_finance.ledger.fifo import Ledger, LedgerAt, build_ledger, ledger_cache
from gibbon_finance.market.benchmarks import Benchmark, BenchmarksError, read_benchmarks
from gibbon_finance.market.cache import (
    CacheError,
    DividendPoint,
    PricePoint,
    has_dividends,
    read_dividends,
    read_prices,
)
from gibbon_finance.market.securities import Security, read_securities
from gibbon_finance.reconcile import ReconcileReport, reconcile
from gibbon_finance.store import read_events
from gibbon_finance.strategies.config import (
    ETF,
    MemberProblem,
    StrategiesError,
    Strategy,
    check_members,
    member_problem,
    read_strategies,
    write_strategies,
)

HUNDRED = Decimal("100")
# Prices older than this many days make the hero show a warning.
STALE_AFTER_DAYS = 7
ATTRIBUTES = ("sector", "region", "asset_class", "currency")
# Rows of every distribution view before the rest folds into "Other (n)".
DISTRIBUTION_ROWS = 7


@dataclass
class Summary:
    # The date of the value: the newest price or statement value used.
    as_of: date
    statement_date: date
    market_value: Decimal
    # None when the cost cannot be trusted (an uncovered sell, or a quantity that differs from the
    # statement). The gain is then unknown too.
    cost: Decimal | None
    gain: Decimal | None
    gain_pct: Decimal | None
    # None when a sell is uncovered.
    realised: Decimal | None
    positions: int
    statements_skipped: int
    # How the value was made. Without market data: 0 priced, 0 unvalued, no price date.
    # price_date is the OLDEST price used, and prices_stale says it is older than a week.
    positions_priced: int = 0
    # Positions with neither a usable price nor a statement value; they are not in market_value.
    positions_unvalued: int = 0
    price_date: date | None = None
    prices_stale: bool = False


@dataclass
class StrategyView:
    strategy: Strategy
    status: StrategyStatus
    # The oldest date among the values of the members in `status`; None when it has none.
    valued_from: date | None
    # What buying alone needs; None when the strategy is unavailable.
    to_band: Decimal | None
    exact: Decimal | None
    # The group's totals in the holdings. The value leaves out members without one; cost and gain
    # are None unless every held member has them.
    market_value: Decimal
    weight_pct: Decimal | None
    cost: Decimal | None
    gain: Decimal | None
    gain_pct: Decimal | None
    # Where the members' value is, by country and by sector.
    countries: ExposureView
    sectors: ExposureView


@dataclass
class Dashboard:
    health: ReconcileReport
    # True when there is nothing to show yet: no events, or no complete statement.
    empty: bool
    summary: Summary | None = None
    history: list[ValuePoint] = field(default_factory=list)
    holdings: list[MarketHolding] = field(default_factory=list)
    # By "position", by each attribute of the securities map, and by "strategy" (a strategy is one
    # row, every other position itself; empty without strategies).
    distribution: dict[str, list[Slice]] = field(default_factory=dict)
    # None when the cache holds no dividends.
    dividends: DividendSummary | None = None
    # None when there are no cash flows. Before tax.
    performance: Performance | None = None
    trades: Trades | None = None
    # None when there is no performance or no benchmarks.csv row. Before tax.
    comparison: Comparison | None = None
    # None without a goal.json. The projection is also None then, and carries `unavailable` when
    # the returns hold fewer than two full years.
    goal: GoalProgress | None = None
    projection: Projection | None = None
    # Why goal.json could not be used (keys, never values). The goal and projection are then
    # None and everything else is unaffected.
    goal_error: str | None = None
    # Why the benchmarks could not be used (benchmarks.csv, or a cache file of a benchmark). The
    # comparison is then None and everything else is unaffected.
    benchmark_error: str | None = None
    # The usable strategies. `strategies_error` says why the file, or a strategy, is left out.
    strategies: list[StrategyView] = field(default_factory=list)
    strategies_error: str | None = None
    # Why exposure.json could not be used. Every holding then has no data.
    exposure_error: str | None = None
    scopes: list[Scope] = field(default_factory=list)
    # Member ISIN -> strategy id, to group the holdings.
    strategy_of: dict[str, str] = field(default_factory=dict)


@dataclass
class ScopedFigures:
    """The figures of one scope: the same calculations as the dashboard's, on its ISINs."""

    scope: Scope
    history: list[ValuePoint]
    performance: Performance | None
    comparison: Comparison | None
    projection: Projection | None
    # The scope's share of the depot's value today; the monthly contribution is scaled by it.
    share_pct: Decimal | None
    goal_error: str | None
    benchmark_error: str | None


@dataclass
class PlanResult:
    unavailable: UnavailableCode | None
    # The new money the plan invests.
    amount: Decimal
    plan: Plan | None


@dataclass
class Candidate:
    """An ETF the strategy editor offers: held now, or already a member."""

    isin: str
    name: str
    held: bool
    member_of: str | None
    # Why a current member cannot stay one.
    problem: MemberProblem | None


@dataclass
class StrategyEditor:
    # As in the file, including strategies with a problem, so they can be repaired.
    strategies: list[Strategy]
    candidates: list[Candidate]
    problems: list[str]


@dataclass
class FundCandidate:
    """An ETF the exposure editor offers: held now, or already with data."""

    isin: str
    name: str
    held: bool


@dataclass
class ExposureEditor:
    funds: list[Fund]
    candidates: list[FundCandidate]


@dataclass
class _Sources:
    """What the health report and the figures both start from."""

    events: list[Event]
    adjustments: list[Adjustment]
    statements: list[Statement]
    ledger_at: LedgerAt


@dataclass
class _Inputs:
    """The data folder, read once, and what every scope shares."""

    data_dir: Path
    events: list[Event]
    adjustments: list[Adjustment]
    statements: list[Statement]
    ledger_at: LedgerAt
    securities: dict[str, Security]
    benchmarks: list[Benchmark]
    benchmark_error: str | None
    prices: dict[str, list[PricePoint]]
    dividend_points: dict[str, list[DividendPoint]]
    history: ValueHistory
    # The newest complete statement and its date.
    newest: Statement
    newest_date: date
    ledger_now: Ledger
    # What the holdings show, the whole depot: today's with cached prices, else the statement's.
    rows: list[MarketHolding]
    # What is held today, for the strategies. The same as `rows` with cached prices.
    held_now: list[MarketHolding]
    goal: Goal | None
    goal_error: str | None
    strategies: list[Strategy]
    strategies_error: str | None
    funds: list[Fund]
    exposure_error: str | None

    @cached_property
    def benchmark_cache(
        self,
    ) -> tuple[dict[str, list[PricePoint]], dict[str, list[DividendPoint]]]:
        """The benchmarks' prices and dividends, read only when a comparison needs them. Kept
        apart from `prices`: the holdings' prices decide between the market and the statement
        view, and a benchmark's must not flip that."""
        return _read_cache(self.data_dir / "market", [item.ticker for item in self.benchmarks])

    @property
    def scopes(self) -> list[Scope]:
        known = known_isins(self.events, self.adjustments)
        return scopes(self.strategies, self.securities, self.adjustments, known)


@dataclass
class _Figures:
    rows: list[MarketHolding]
    summary: Summary
    history: list[ValuePoint]
    dividends: DividendSummary | None
    performance: Performance | None
    comparison: Comparison | None
    benchmark_error: str | None


def load(data_dir: Path, today: date | None = None) -> Dashboard:
    """Read the folder and compute the dashboard. Raises the store, ledger, adjustments, securities
    and holdings' cache errors unchanged; a missing file or folder is empty, not an error. A
    broken goal.json, strategies.json, exposure.json or benchmarks.csv (or the cache file of a
    benchmark) is optional input, so it only fills `goal_error`, `strategies_error`,
    `exposure_error` or `benchmark_error`. Without cached prices the result is the statement view,
    whatever the map says."""
    data_dir = Path(data_dir)
    sources = _read_sources(data_dir)
    report = reconcile(sources.events, sources.adjustments, sources.statements, sources.ledger_at)
    inputs = _read(data_dir, sources)
    if inputs is None:
        return Dashboard(health=report, empty=True)

    figures = _figures(inputs, None, inputs.history, today)
    summary = figures.summary
    goal = inputs.goal
    views = _strategy_views(inputs)
    rows = figures.rows
    return Dashboard(
        health=report,
        empty=False,
        summary=summary,
        history=figures.history,
        holdings=rows,
        distribution={
            "position": distribution(
                [(row.name, row.market_value) for row in rows if row.market_value is not None],
                top_n=DISTRIBUTION_ROWS,
            ),
            **{
                name: by_attribute(rows, inputs.securities, name, top_n=DISTRIBUTION_ROWS)
                for name in ATTRIBUTES
            },
            "strategy": _by_strategy(rows, views),
        },
        dividends=figures.dividends,
        performance=figures.performance,
        trades=trades(
            inputs.events,
            inputs.ledger_now,
            rows,
            DividendData(
                inputs.adjustments,
                dividend_sources(inputs.adjustments, inputs.securities, inputs.dividend_points),
            ),
        ),
        comparison=figures.comparison,
        benchmark_error=figures.benchmark_error,
        goal_error=inputs.goal_error,
        goal=None if goal is None else progress(goal, summary.market_value),
        projection=(
            None
            if goal is None
            else project(goal, summary.as_of, summary.market_value, figures.performance)
        ),
        strategies=views,
        strategies_error=inputs.strategies_error,
        exposure_error=inputs.exposure_error,
        scopes=inputs.scopes,
        strategy_of={
            member.isin: view.strategy.id for view in views for member in view.strategy.members
        },
    )


def load_scope(data_dir: Path, scope_id: str, today: date | None = None) -> ScopedFigures | None:
    """The figures of one scope, or None for an unknown id or an empty folder. The same errors as
    `load`. For `depot` the figures equal those of `load`."""
    inputs = _read(Path(data_dir))
    if inputs is None:
        return None
    scope = next((item for item in inputs.scopes if item.id == scope_id), None)
    if scope is None:
        return None
    history = inputs.history
    if scope.isins is not None:
        history = value_history(
            inputs.events, inputs.adjustments, inputs.statements, scope.isins, inputs.ledger_at
        )
    figures = _figures(inputs, scope.isins, history, today)

    value = figures.summary.market_value
    depot_value = _total(inputs.rows)
    # Both from the depot's rows, so the two sides of the share have one valuation date.
    in_scope = [row for row in inputs.rows if scope.isins is None or row.isin in scope.isins]
    share = _total(in_scope) / depot_value if depot_value else Decimal("0")
    projection = None
    if inputs.goal is not None:
        goal = inputs.goal
        # The goal's monthly saving is for the whole depot.
        if scope.id != DEPOT:
            goal = goal.model_copy(update={"monthly": goal.monthly * share})
        projection = project(goal, figures.summary.as_of, value, figures.performance)
    return ScopedFigures(
        scope=scope,
        history=figures.history,
        performance=figures.performance,
        comparison=figures.comparison,
        projection=projection,
        share_pct=share * HUNDRED if depot_value else None,
        goal_error=inputs.goal_error,
        benchmark_error=figures.benchmark_error,
    )


def load_plan(
    data_dir: Path,
    strategy_id: str,
    mode: Literal["buy", "sell"],
    amount: Decimal | None,
    target: Literal["band", "exact"],
) -> PlanResult | None:
    """The trades that bring a strategy back, or None for an unknown id. Without an `amount`, the
    buy mode invests what `target` needs and the sell mode adds nothing."""
    inputs = _read(Path(data_dir))
    if inputs is None:
        return None
    strategy = next((item for item in inputs.strategies if item.id == strategy_id), None)
    if strategy is None:
        return None
    current = status(strategy, inputs.held_now, _names(inputs.events))
    zero = Decimal("0")
    if current.unavailable is not None:
        return PlanResult(current.unavailable, amount or zero, None)
    if mode == "sell":
        amount = amount or zero
        return PlanResult(None, amount, sell_plan(current, inputs.ledger_now, amount))
    if amount is None:
        to_band, exact = cash_needed(current)
        amount = to_band if target == "band" else exact
    return PlanResult(None, amount, buy_plan(current, amount))


def load_editor(data_dir: Path) -> StrategyEditor:
    """What the strategy editor needs. Raises `StrategiesError` for a file that cannot be read:
    saving over it would throw away what is in it."""
    data_dir = Path(data_dir)
    events = read_events(data_dir / "events.csv")
    adjustments = read_adjustments(data_dir / "adjustments.csv")
    securities = read_securities(data_dir / "securities.csv")
    strategies = read_strategies(data_dir / "strategies.json")

    positions = build_ledger(events, adjustments).positions
    names = _names(events)
    member_of = {member.isin: item.id for item in strategies for member in item.members}
    etfs = {isin for isin, security in securities.items() if security.asset_class == ETF}
    candidates = [
        Candidate(
            isin=isin,
            name=(positions[isin].name if isin in positions else None) or names.get(isin, isin),
            held=isin in positions,
            member_of=member_of.get(isin),
            problem=(member_problem(isin, securities, adjustments) if isin in member_of else None),
        )
        for isin in set(member_of) | (etfs & set(positions))
    ]
    return StrategyEditor(
        strategies=strategies,
        candidates=sorted(candidates, key=lambda item: (item.name.casefold(), item.isin)),
        problems=check_members(strategies, securities, adjustments),
    )


def save_strategies(data_dir: Path, strategies: Sequence[Strategy]) -> None:
    """Replace strategies.json. Raises `StrategiesError` when a member cannot be one, or for any
    rule of the file; the old file then stays."""
    data_dir = Path(data_dir)
    problems = check_members(
        strategies,
        read_securities(data_dir / "securities.csv"),
        read_adjustments(data_dir / "adjustments.csv"),
    )
    if problems:
        raise StrategiesError("; ".join(problems))
    write_strategies(data_dir / "strategies.json", strategies)


def load_exposure(data_dir: Path) -> ExposureEditor:
    """What the exposure editor needs. Raises `ExposureError` for a file that cannot be read:
    saving over it would throw away what is in it."""
    data_dir = Path(data_dir)
    events = read_events(data_dir / "events.csv")
    adjustments = read_adjustments(data_dir / "adjustments.csv")
    securities = read_securities(data_dir / "securities.csv")
    funds = read_exposure(data_dir / "exposure.json")

    positions = build_ledger(events, adjustments).positions
    names = _names(events)
    etfs = {isin for isin, security in securities.items() if security.asset_class == ETF}
    candidates = [
        FundCandidate(
            isin=isin,
            name=(positions[isin].name if isin in positions else None) or names.get(isin, isin),
            held=isin in positions,
        )
        for isin in {fund.isin for fund in funds} | (etfs & set(positions))
    ]
    return ExposureEditor(
        funds=funds,
        candidates=sorted(candidates, key=lambda item: (item.name.casefold(), item.isin)),
    )


def save_exposure(data_dir: Path, funds: Sequence[Fund]) -> None:
    """Replace exposure.json. Raises `ExposureError` for any rule of the file; the old file then
    stays."""
    write_exposure(Path(data_dir) / "exposure.json", funds)


def goal_images_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "goal-images"


def load_goal(data_dir: Path) -> Goal | None:
    """The saved goal, for its editor. Raises `GoalError` for a file that cannot be read: saving
    over it would throw away what is in it."""
    return read_goal(Path(data_dir) / "goal.json")


def save_goal(data_dir: Path, goal: Goal) -> None:
    """Replace goal.json, then delete the pictures the old goal listed and this one does not, and
    unlisted pictures older than a day. A fresh unlisted picture is another tab's upload and
    stays. Raises `GoalError` for a listed picture that has no file; the old goal and every
    picture then stay."""
    folder = goal_images_dir(data_dir)
    for i, name in enumerate(goal.images):
        if image_path(folder, name) is None:
            raise GoalError(f"images[{i}] was not uploaded")
    path = Path(data_dir) / "goal.json"
    try:
        previous = read_goal(path)
    except GoalError:
        # A file nobody can read lists no picture we could know of.
        previous = None
    dropped = set(previous.images if previous is not None else []) - set(goal.images)
    write_goal(path, goal)
    prune(folder, goal.images, dropped, time.time() - UPLOAD_TTL_SECONDS)


def _statements_dir(data_dir: Path) -> Path:
    return data_dir / "raw" / STATEMENTS_FOLDER


def _read_sources(data_dir: Path) -> _Sources:
    events = read_events(data_dir / "events.csv")
    adjustments = read_adjustments(data_dir / "adjustments.csv")
    statements = load_statements(_statements_dir(data_dir))
    return _Sources(events, adjustments, statements, ledger_cache(events, adjustments))


def _read(data_dir: Path, sources: _Sources | None = None) -> _Inputs | None:
    """The shared inputs, or None when there is nothing to show: no events, or no complete
    statement. The optional files are not read then, so a broken one cannot fail an empty folder."""
    sources = sources or _read_sources(data_dir)
    events, adjustments = sources.events, sources.adjustments
    statements, ledger_at = sources.statements, sources.ledger_at
    history = value_history(events, adjustments, statements, ledger_at=ledger_at)
    if not events or not history.points:
        return None

    securities = read_securities(data_dir / "securities.csv")
    benchmarks, benchmark_error = _read_benchmarks(data_dir / "benchmarks.csv")
    holding_tickers = [item.ticker for item in securities.values() if item.ticker]
    prices, dividend_points = _read_cache(data_dir / "market", holding_tickers)
    newest_date = history.points[-1].date
    # Only complete statements count, as in value_history: another statement on the same date
    # may be incomplete and must not be picked.
    newest = [statement for statement in statements if is_complete(statement)][-1]
    ledger_at_date = ledger_at(newest_date)
    ledger_now = ledger_at(None)
    if any(prices.values()):
        rows = current_holdings(ledger_now, ledger_at_date, securities, prices, newest)
        held_now = rows
    else:
        rows = _statement_rows(newest, ledger_at_date)
        # A plan trades what is held today. A statement value is used only for an unchanged
        # quantity, so after a later trade the member has no value rather than a wrong one.
        held_now = current_holdings(ledger_now, ledger_at_date, securities, {}, newest)

    goal, goal_error = _read_goal(data_dir / "goal.json")
    strategies, strategies_error = _read_usable_strategies(
        data_dir / "strategies.json", securities, adjustments
    )
    funds, exposure_error = _read_funds(data_dir / "exposure.json")
    return _Inputs(
        data_dir=data_dir,
        events=events,
        adjustments=adjustments,
        statements=statements,
        ledger_at=ledger_at,
        securities=securities,
        benchmarks=benchmarks,
        benchmark_error=benchmark_error,
        prices=prices,
        dividend_points=dividend_points,
        history=history,
        newest=newest,
        newest_date=newest_date,
        ledger_now=ledger_now,
        rows=rows,
        held_now=held_now,
        goal=goal,
        goal_error=goal_error,
        strategies=strategies,
        strategies_error=strategies_error,
        funds=funds,
        exposure_error=exposure_error,
    )


def _figures(
    inputs: _Inputs,
    isins: frozenset[str] | None,
    history: ValueHistory,
    today: date | None,
) -> _Figures:
    """The values and returns of the whole depot (`isins` None) or of a scope. `history` is the
    value history of the same ISINs."""

    def wanted(isin: str) -> bool:
        return isins is None or isin in isins

    events, adjustments = inputs.events, inputs.adjustments
    rows = [row for row in inputs.rows if wanted(row.isin)]
    uncovered = [item for item in inputs.ledger_now.uncovered if wanted(item.isin)]
    # Only the depot's summary shows it.
    realised = realised_total(inputs.ledger_now) if isins is None else None

    points = history.points
    # The points the returns end on. The "today" point joins them only when it is one valuation.
    performance_points = points
    if any(inputs.prices.values()):
        # The last day the holdings changed: a trade, or a hand-kept adjustment.
        last_change = max(
            (item.date for item in [*events, *adjustments] if wanted(item.isin)),
            default=inputs.newest_date,
        )
        summary = _market_summary(
            rows, inputs.newest_date, last_change, history.skipped, realised, today
        )
        today_point = None
        if points or rows:
            today_point = _today_point(summary, points[-1].date if points else None)
        if today_point is not None:
            points = [*points, today_point]
            if _one_valuation_date(rows, last_change):
                performance_points = points
    else:
        # The newest point from the depot's last complete statement on. A scope can have a newer
        # one, when only a position outside it lacks a value; its rows then come from there too.
        # A scope bought after the last statement has none.
        last = points[-1] if points and points[-1].date >= inputs.newest_date else None
        valued_on = inputs.newest_date if last is None else last.date
        if valued_on > inputs.newest_date:
            statement = [
                item
                for item in inputs.statements
                if item.date == valued_on and is_complete(item, isins)
            ][-1]
            statement_rows = _statement_rows(statement, inputs.ledger_at(valued_on))
            rows = [row for row in statement_rows if wanted(row.isin)]
        value = _total(rows) if last is None else last.market_value
        cost = None if last is None else last.cost
        gain = value - cost if cost is not None else None
        summary = Summary(
            as_of=valued_on,
            statement_date=valued_on,
            market_value=value,
            cost=cost,
            gain=gain,
            gain_pct=gain / cost * HUNDRED if gain is not None and cost else None,
            realised=realised,
            positions=len(rows),
            statements_skipped=history.skipped,
        )

    dividends = None
    flows_of_dividends = None
    # Fetched files with no payouts are known zero: `[]`, not `None`, which is "no data".
    if inputs.dividend_points:
        securities = {isin: item for isin, item in inputs.securities.items() if wanted(isin)}
        flows_of_dividends, not_converted, uncertain = dividend_flows(
            events, adjustments, securities, inputs.dividend_points
        )
        dividends = summarise_dividends(flows_of_dividends, not_converted, uncertain)
    flows = [flow for flow in cash_flows(events, adjustments) if wanted(flow.isin)]
    returns = performance(
        performance_points,
        flows,
        flows_of_dividends,
        rows,
        adjustments,
        uncovered,
        isins_without_dividend_data(
            events, adjustments, inputs.securities, inputs.dividend_points, isins
        ),
        dividends.uncertain_count if dividends is not None else 0,
    )
    comparison = None
    benchmark_error = inputs.benchmark_error
    try:
        comparison = compare(
            inputs.benchmarks,
            *inputs.benchmark_cache,
            returns,
            performance_points,
            flows,
            flows_of_dividends,
        )
    except CacheError as exc:
        benchmark_error = str(exc)
    return _Figures(rows, summary, points, dividends, returns, comparison, benchmark_error)


def _total(rows: list[MarketHolding]) -> Decimal:
    return sum((row.market_value for row in rows if row.market_value is not None), Decimal("0"))


def _names(events: list[Event]) -> dict[str, str]:
    """The latest name each ISIN was traded under."""
    return {event.isin: event.name for event in sorted(events, key=lambda event: event.date)}


def _strategy_views(inputs: _Inputs) -> list[StrategyView]:
    names = _names(inputs.events)
    depot = _total(inputs.rows)
    views = []
    for strategy in inputs.strategies:
        members = {member.isin for member in strategy.members}
        held = [row for row in inputs.rows if row.isin in members]
        current = status(strategy, inputs.held_now, names)
        dates = [
            row.value_date
            for row in inputs.held_now
            if row.isin in members and row.value_date is not None
        ]
        needed = (None, None) if current.unavailable else cash_needed(current)
        value = _total(held)
        costs = [row.cost for row in held if row.cost is not None]
        cost = sum(costs, Decimal("0")) if len(costs) == len(held) else None
        valued = all(row.market_value is not None for row in held)
        gain = value - cost if cost is not None and valued else None
        views.append(
            StrategyView(
                strategy=strategy,
                status=current,
                valued_from=min(dates, default=None),
                to_band=needed[0],
                exact=needed[1],
                market_value=value,
                weight_pct=value / depot * HUNDRED if depot else None,
                cost=cost,
                gain=gain,
                gain_pct=gain / cost * HUNDRED if gain is not None and cost else None,
                countries=look_through(held, inputs.funds, "countries"),
                sectors=look_through(held, inputs.funds, "sectors"),
            )
        )
    return views


def _by_strategy(rows: list[MarketHolding], views: list[StrategyView]) -> list[Slice]:
    """Each strategy as one row and every other position as itself."""
    if not views:
        return []
    grouped = {member.isin for view in views for member in view.strategy.members}
    items = [(view.strategy.name, view.market_value) for view in views if view.market_value]
    items += [
        (row.name, row.market_value)
        for row in rows
        if row.isin not in grouped and row.market_value is not None
    ]
    return distribution(items, top_n=DISTRIBUTION_ROWS)


def _read_usable_strategies(
    path: Path, securities: dict[str, Security], adjustments: list[Adjustment]
) -> tuple[list[Strategy], str | None]:
    """The strategies that can be computed, and what is wrong with the rest. securities.csv can
    change under a valid file, so a bad member leaves out its strategy only."""
    try:
        strategies = read_strategies(path)
    except StrategiesError as exc:
        return [], str(exc)
    problems = check_members(strategies, securities, adjustments)
    usable = [s for s in strategies if not check_members([s], securities, adjustments)]
    return usable, "; ".join(problems) or None


def _read_funds(path: Path) -> tuple[list[Fund], str | None]:
    try:
        return read_exposure(path), None
    except ExposureError as exc:
        return [], str(exc)


def _read_benchmarks(path: Path) -> tuple[list[Benchmark], str | None]:
    try:
        return read_benchmarks(path), None
    except BenchmarksError as exc:
        return [], f"data/benchmarks.csv: {exc}"


def _read_goal(path: Path) -> tuple[Goal | None, str | None]:
    try:
        goal = read_goal(path)
    except GoalError as exc:
        # Named here: the editor cannot repair this file, so the user has to find it.
        return None, f"data/goal.json: {exc}"
    if goal is None and path.with_suffix(".toml").exists():
        # Without this the goal of an earlier version would disappear without a word.
        return None, "data/goal.toml is no longer read. Enter the goal on Config → Goal."
    return goal, None


def _read_cache(
    cache_dir: Path, tickers: list[str]
) -> tuple[dict[str, list[PricePoint]], dict[str, list[DividendPoint]]]:
    tickers = sorted(set(tickers))
    prices = {ticker: read_prices(cache_dir, ticker) for ticker in tickers}
    # Only tickers whose dividends were fetched: a missing file is not "no dividends".
    dividends = {
        ticker: read_dividends(cache_dir, ticker)
        for ticker in tickers
        if has_dividends(cache_dir, ticker)
    }
    return prices, dividends


def _statement_rows(statement: Statement, ledger_at_date: Ledger) -> list[MarketHolding]:
    return [_from_statement(row, statement.date) for row in holdings(statement, ledger_at_date)]


def _from_statement(row: Holding, statement_date: date) -> MarketHolding:
    """A statement-only row in the shape of a market row, so the API has one holdings type."""
    has_value = row.market_value is not None
    return MarketHolding(
        isin=row.isin,
        name=row.name,
        qty=row.qty,
        cost=row.cost,
        market_value=row.market_value,
        value_source="statement" if has_value else None,
        value_date=statement_date if has_value else None,
        statement_value=row.market_value,
        gain=row.gain,
        gain_pct=row.gain_pct,
        weight_pct=row.weight_pct,
    )


def _market_summary(
    rows: list[MarketHolding],
    statement_date: date,
    last_change: date,
    statements_skipped: int,
    realised: Decimal | None,
    today: date | None,
) -> Summary:
    values = [row.market_value for row in rows if row.market_value is not None]
    total = sum(values, Decimal("0"))
    # A cost or gain needs every position: a partial sum would be a wrong number.
    costs = [row.cost for row in rows if row.cost is not None]
    cost = sum(costs, Decimal("0")) if len(costs) == len(rows) else None
    gain = total - cost if cost is not None and len(values) == len(rows) else None
    priced_dates = [
        row.value_date for row in rows if row.value_source == "price" and row.value_date
    ]
    # The oldest price used, so one stale ticker is not hidden by fresh ones.
    price_date = min(priced_dates, default=None)
    value_dates = [row.value_date for row in rows if row.value_date is not None]
    age = ((today or date.today()) - price_date) if price_date is not None else timedelta(0)
    return Summary(
        # The holdings are the ones held after the last change, valued at the newest values: a
        # trade after the newest quote must not be dated before the trade.
        as_of=max([statement_date, last_change, *value_dates]),
        statement_date=statement_date,
        market_value=total,
        cost=cost,
        gain=gain,
        gain_pct=gain / cost * HUNDRED if gain is not None and cost else None,
        realised=realised,
        positions=len(rows),
        statements_skipped=statements_skipped,
        positions_priced=len(priced_dates),
        positions_unvalued=len(rows) - len(values),
        price_date=price_date,
        prices_stale=age > timedelta(days=STALE_AFTER_DAYS),
    )


def _one_valuation_date(rows: list[MarketHolding], last_change: date) -> bool:
    """Whether every position is valued at a price that is not older than the last change of the
    holdings, and the prices are at most `STALE_AFTER_DAYS` apart. Then the market value is one
    valuation, and the flows up to its date match it. A position valued at an older statement, or
    at a price before a later trade or opening lot, would not match them."""
    days = [row.value_date for row in rows if row.value_source == "price" and row.value_date]
    if len(days) < len(rows):
        return False
    return not days or (
        min(days) >= last_change and max(days) - min(days) <= timedelta(days=STALE_AFTER_DAYS)
    )


def _today_point(summary: Summary, last_statement_day: date | None) -> ValuePoint | None:
    """A chart point for the market value, only when every position has a value (a partial sum
    would draw a false dip) and it is newer than the last statement."""
    older = last_statement_day is not None and summary.as_of <= last_statement_day
    if summary.positions_unvalued or older:
        return None
    return ValuePoint(date=summary.as_of, market_value=summary.market_value, cost=summary.cost)
