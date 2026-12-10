"""The same-cash-flow benchmark: what the user's buys and sells would have done in a benchmark
ticker instead. Every buy buys benchmark units at that day's close, every sell sells units worth
the same amount, and the benchmark's dividends are cash flows on the ex-date, as the user's are.
Exact Decimal, no rounding: the API rounds. Reading the cache and the list is
`gibbon_finance.dashboard`'s job."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from gibbon_finance.analytics.market import EUR, DividendFlow
from gibbon_finance.analytics.performance import Performance, Returns, difference, percent, xirr
from gibbon_finance.analytics.portfolio import ValuePoint
from gibbon_finance.analytics.trades import DAYS_PER_YEAR
from gibbon_finance.ledger.cashflows import CashFlow
from gibbon_finance.market.benchmarks import Benchmark
from gibbon_finance.market.cache import DividendPoint, PricePoint

UnavailableCode = Literal["no_prices", "not_eur", "starts_late", "ends_early", "has_gap"]

# The longest gap between a date and the closest close the simulation accepts: weekends and a
# long holiday. Before the first close it is the same window.
_GAP_DAYS = 7
_ZERO = Decimal(0)


@dataclass(frozen=True)
class Unavailable:
    """The benchmark cannot be simulated; `code` says why."""

    code: UnavailableCode


@dataclass(frozen=True)
class Simulation:
    # (date, units held after that day's flows): one entry per flow date, sorted by date.
    units_by_day: list[tuple[date, Decimal]]
    # The simulated cash flows in investor sign: a buy is negative, a sell is positive. A sell is
    # what the units sold fetched, so a clamped sell is smaller than the user's.
    flows: list[tuple[date, Decimal]]
    # The benchmark's dividends on their ex-dates, gross, positive. `None` when there is no
    # usable dividend data: never fetched, or in another currency. An empty list is a ticker
    # that paid nothing.
    dividend_flows: list[tuple[date, Decimal]] | None
    # Sells larger than the units held, cut down to the units held.
    clamped_sells: int
    # What the clamped sells could not pay out: the user's sell amounts minus the simulated ones.
    withdrawal_shortfall: Decimal

    def units_on(self, day: date) -> Decimal:
        """The units held after the flows of `day`."""
        return _units(self.units_by_day, day, strict=False)


@dataclass(frozen=True)
class SeriesPoint:
    date: date
    value: Decimal


@dataclass(frozen=True)
class Variant:
    """The benchmark against the user, with or without dividends. A positive difference means the
    user is ahead. Any figure is `None` when it cannot be given."""

    # Annualised; None under a year.
    xirr_pct: Decimal | None
    mine_xirr_pct: Decimal | None
    # The user's XIRR minus the benchmark's, in percentage points.
    xirr_diff_pp: Decimal | None
    # The final value, plus the dividends received in the "with" variant.
    total: Decimal
    mine_total: Decimal | None
    # The user's total minus the benchmark's, plus the `withdrawal_shortfall`: the money the user
    # took out that the benchmark could not.
    total_diff: Decimal | None


@dataclass(frozen=True)
class BenchmarkResult:
    ticker: str
    label: str
    # Why the benchmark could not be simulated. Then the figures below are empty.
    unavailable: UnavailableCode | None
    final_value: Decimal | None
    clamped_sells: int
    # The user's withdrawals the benchmark could not match (see `Simulation`); zero if none.
    withdrawal_shortfall: Decimal
    # The benchmark's value at each valuation point from the first flow to `Comparison.as_of`.
    series: list[SeriesPoint]
    # `None` when the benchmark has no usable dividend data.
    with_dividends: Variant | None
    without_dividends: Variant | None


@dataclass(frozen=True)
class Comparison:
    as_of: date
    start: date
    # The user's market value on `as_of`, and at each of the points `series` runs over.
    mine_value: Decimal
    mine_series: list[SeriesPoint]
    benchmarks: list[BenchmarkResult]


def price_on_or_before(prices: list[PricePoint], day: date) -> PricePoint | None:
    """The close on `day`, else the last close before it. `prices` is sorted by date."""
    index = bisect_right(prices, day, key=lambda price: price.date)
    return prices[index - 1] if index else None


def simulate(
    flows: list[CashFlow],
    prices: list[PricePoint],
    dividends: list[DividendPoint] | None,
    as_of: date,
) -> Simulation | Unavailable:
    """Run the flows dated up to `as_of` through the benchmark's closes.

    A flow takes the close on its date, else the last one before it if that is at most a week
    old; before the first close, the first close if it is within a week. The value on `as_of`
    needs a close on or before it, at most a week old. A sell that asks for more units than are
    held sells the units held. The ex-date dividend is paid on the units held before that day's
    flows."""
    if not prices:
        return Unavailable("no_prices")
    if any(price.currency != EUR for price in prices):
        return Unavailable("not_eur")
    if as_of - prices[-1].date > timedelta(days=_GAP_DAYS):
        return Unavailable("ends_early")
    # The final value may not use a close from after its own date.
    if as_of < prices[0].date:
        return Unavailable("starts_late")
    if _close_for(prices, as_of) is None:
        return Unavailable("has_gap")

    units = _ZERO
    units_by_day: list[tuple[date, Decimal]] = []
    simulated: list[tuple[date, Decimal]] = []
    clamped_sells = 0
    shortfall = _ZERO
    for flow in sorted((item for item in flows if item.date <= as_of), key=lambda f: f.date):
        price = _close_for(prices, flow.date)
        if price is None:
            return Unavailable("starts_late" if flow.date < prices[0].date else "has_gap")
        if flow.amount < 0:
            units += -flow.amount / price.close
            simulated.append((flow.date, flow.amount))
        elif flow.amount > 0:
            wanted = flow.amount / price.close
            if wanted > units:
                wanted = units
                clamped_sells += 1
            units -= wanted
            simulated.append((flow.date, wanted * price.close))
            shortfall += flow.amount - wanted * price.close
        if units_by_day and units_by_day[-1][0] == flow.date:
            units_by_day.pop()
        units_by_day.append((flow.date, units))

    return Simulation(
        units_by_day=units_by_day,
        flows=simulated,
        dividend_flows=_dividend_flows(units_by_day, dividends, as_of),
        clamped_sells=clamped_sells,
        withdrawal_shortfall=shortfall,
    )


def _close_for(prices: list[PricePoint], day: date) -> PricePoint | None:
    """The close a trade or a value on `day` uses; `None` when none is within a week."""
    price = price_on_or_before(prices, day)
    if price is None:
        price = prices[0]
    return price if abs(day - price.date) <= timedelta(days=_GAP_DAYS) else None


def _dividend_flows(
    units_by_day: list[tuple[date, Decimal]],
    dividends: list[DividendPoint] | None,
    as_of: date,
) -> list[tuple[date, Decimal]] | None:
    if dividends is None or any(item.currency != EUR for item in dividends):
        return None
    paid: list[tuple[date, Decimal]] = []
    for item in dividends:
        if item.ex_date > as_of:
            continue
        held = _units(units_by_day, item.ex_date, strict=True)
        if held:
            paid.append((item.ex_date, held * item.amount))
    return paid


def _units(units_by_day: list[tuple[date, Decimal]], day: date, strict: bool) -> Decimal:
    """The units after the flows dated up to `day`, or before the flows of `day` if `strict`."""
    find = bisect_left if strict else bisect_right
    index = find(units_by_day, day, key=lambda item: item[0])
    return units_by_day[index - 1][1] if index else _ZERO


def compare(
    benchmarks: list[Benchmark],
    prices_by_ticker: dict[str, list[PricePoint]],
    dividends_by_ticker: dict[str, list[DividendPoint]],
    performance: Performance | None,
    points: list[ValuePoint],
    flows: list[CashFlow],
    dividend_flows: list[DividendFlow] | None,
) -> Comparison | None:
    """Put each benchmark next to the user's returns, on the dates of `performance`.

    The user's XIRR is read from `performance`, never recomputed. A ticker missing from
    `prices_by_ticker` has no prices; one missing from `dividends_by_ticker` has no dividend data.
    `None` without a `performance` or without benchmarks."""
    if performance is None or not benchmarks:
        return None
    as_of = performance.as_of
    dates = sorted({p.date for p in points if performance.start <= p.date <= as_of})
    mine_by_date = {p.date: p.market_value for p in points}
    mine_value = mine_by_date[as_of]
    mine_dividends = (
        None
        if dividend_flows is None
        else sum((item.amount for item in dividend_flows if item.date <= as_of), _ZERO)
    )
    results = [
        _result(
            item,
            prices_by_ticker.get(item.ticker, []),
            dividends_by_ticker.get(item.ticker),
            flows,
            dates,
            performance,
            mine_value,
            mine_dividends,
        )
        for item in benchmarks
    ]
    mine_series = [SeriesPoint(day, mine_by_date[day]) for day in dates]
    return Comparison(as_of, performance.start, mine_value, mine_series, results)


def _result(
    benchmark: Benchmark,
    prices: list[PricePoint],
    dividends: list[DividendPoint] | None,
    flows: list[CashFlow],
    dates: list[date],
    performance: Performance,
    mine_value: Decimal,
    mine_dividends: Decimal | None,
) -> BenchmarkResult:
    as_of = performance.as_of
    simulation = simulate(flows, prices, dividends, as_of)
    # Every point of the series needs a close of its own too, not only the flows.
    if not isinstance(simulation, Unavailable) and any(
        _close_for(prices, day) is None for day in dates
    ):
        simulation = Unavailable("has_gap")
    if isinstance(simulation, Unavailable):
        return BenchmarkResult(
            benchmark.ticker, benchmark.label, simulation.code, None, 0, _ZERO, [], None, None
        )

    def value_on(day: date) -> Decimal:
        close = _close_for(prices, day)
        assert close is not None  # checked above for every date, and by `simulate` for `as_of`
        return simulation.units_on(day) * close.close

    final_value = value_on(as_of)
    long_enough = (as_of - performance.start).days >= DAYS_PER_YEAR

    def variant(
        income: list[tuple[date, Decimal]],
        mine: Returns | None,
        mine_total: Decimal | None,
    ) -> Variant:
        total = final_value + sum((amount for _, amount in income), _ZERO)
        bench = None
        if long_enough:
            bench = percent(xirr([*simulation.flows, *income, (as_of, final_value)]))
        mine_xirr = None if mine is None else mine.xirr_pct
        total_diff = difference(mine_total, total)
        return Variant(
            xirr_pct=bench,
            mine_xirr_pct=mine_xirr,
            xirr_diff_pp=difference(mine_xirr, bench),
            total=total,
            mine_total=mine_total,
            total_diff=None if total_diff is None else total_diff + simulation.withdrawal_shortfall,
        )

    with_dividends = None
    if simulation.dividend_flows is not None:
        mine_total = None if mine_dividends is None else mine_value + mine_dividends
        with_dividends = variant(simulation.dividend_flows, performance.with_dividends, mine_total)
    return BenchmarkResult(
        ticker=benchmark.ticker,
        label=benchmark.label,
        unavailable=None,
        final_value=final_value,
        clamped_sells=simulation.clamped_sells,
        withdrawal_shortfall=simulation.withdrawal_shortfall,
        series=[SeriesPoint(day, value_on(day)) for day in dates],
        with_dividends=with_dividends,
        without_dividends=variant([], performance.without_dividends, mine_value),
    )
