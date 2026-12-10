"""Return figures: the internal rate of return (XIRR), time-weighted return (TWR), per-year and
per-position returns. Pure functions on values the caller has already read; no file I/O. The
rates are solver or ratio results, not money, so the XIRR solver works in `float` and returns a
`Decimal` of the result. Percentages are ×100 and unrounded: the API rounds. Everything is before
tax."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from gibbon_finance.analytics.market import DividendFlow, MarketHolding, lineage
from gibbon_finance.analytics.portfolio import HUNDRED, ValuePoint
from gibbon_finance.ledger.adjustments import Adjustment
from gibbon_finance.ledger.cashflows import CashFlow
from gibbon_finance.ledger.fifo import Uncovered

_LOW = -0.9999
_HIGH = 10.0
_HIGHEST = 1e9
_WIDTH = 1e-12
_MAX_ITERATIONS = 200
_DAYS_PER_YEAR = 365
ZERO = Decimal("0")
# A year ends at the newest valuation point dated in this window of December.
YEAR_END_FIRST_DAY = 24


@dataclass(frozen=True)
class YearReturn:
    year: int
    # The valuation points the year runs between; None when the year has no such point.
    start: date | None
    end: date | None
    # The year has not ended: it runs to the last valuation point.
    partial: bool
    # Money-weighted return over the year (not annualised).
    mwr_pct: Decimal | None
    # Time-weighted return over the year (not annualised).
    twr_pct: Decimal | None


@dataclass(frozen=True)
class PositionReturn:
    isin: str
    name: str
    # Annualised; None under a year, or when the cost or value is not trusted.
    xirr_pct: Decimal | None


@dataclass(frozen=True)
class Returns:
    # Annualised; None under a year, or when the ledger does not match the statements.
    xirr_pct: Decimal | None
    # Cumulative since `Performance.start`.
    twr_pct: Decimal | None
    twr_pa_pct: Decimal | None
    per_year: list[YearReturn]
    per_position: list[PositionReturn]


@dataclass(frozen=True)
class IndexPoint:
    date: date
    with_dividends: Decimal | None
    without_dividends: Decimal | None


@dataclass(frozen=True)
class Performance:
    # The date of the last valuation point. Flows after it are left out.
    as_of: date
    # The date of the first cash flow.
    start: date
    # How many periods the TWR is linked from, and the longest of them.
    periods: int
    longest_period_days: int
    # None when there is no dividend data at all.
    with_dividends: Returns | None
    without_dividends: Returns
    # In percentage points: with minus without.
    dividend_effect_xirr_pp: Decimal | None
    dividend_effect_twr_pp: Decimal | None
    dividends_missing_isins: int
    dividends_uncertain_count: int
    # The time-weighted return as an index (100 the day before the first flow), to compare
    # scopes of different size. One entry per valuation point.
    twr_index: list[IndexPoint] = field(default_factory=list)


def xirr(flows: list[tuple[date, Decimal]]) -> Decimal | None:
    """The yearly rate `r` where the flows' present value is zero, Actual/365 from the earliest
    date. Money out of the investor is negative, money in is positive. The flows may be unsorted
    and may share dates.

    Bisection on `r` from -0.9999 up to 10, and up to 10^9 if there is no sign change below (a
    10% gain in a week is about 14,000% a year). `None` when there is no positive and negative
    flow, or no sign change in that range. With several sign changes in the flows there can be
    several roots; this returns one of them."""
    amounts = [(day, float(amount)) for day, amount in flows if amount != 0]
    if not any(a > 0 for _, a in amounts) or not any(a < 0 for _, a in amounts):
        return None
    first = min(day for day, _ in amounts)
    years = [((day - first).days / _DAYS_PER_YEAR, a) for day, a in amounts]

    def npv(rate: float) -> float:
        return sum(a * (1 + rate) ** -t for t, a in years)

    try:
        low, high = _LOW, _HIGH
        npv_low, npv_high = npv(low), npv(high)
        while npv_low != 0 and (npv_low > 0) == (npv_high > 0) and high < _HIGHEST:
            high *= 10
            npv_high = npv(high)
        if npv_low == 0:
            return Decimal(str(low))
        if npv_high == 0:
            return Decimal(str(high))
        if (npv_low > 0) == (npv_high > 0):
            return None
        for _ in range(_MAX_ITERATIONS):
            if high - low < _WIDTH * (1 + abs(low)):
                break
            mid = (low + high) / 2
            npv_mid = npv(mid)
            if npv_mid == 0:
                return Decimal(str(mid))
            if (npv_mid > 0) == (npv_low > 0):
                low, npv_low = mid, npv_mid
            else:
                high = mid
        return Decimal(str((low + high) / 2))
    except OverflowError:
        return None


def performance(
    points: list[ValuePoint],
    flows: list[CashFlow],
    dividends: list[DividendFlow] | None,
    holdings: list[MarketHolding],
    adjustments: list[Adjustment],
    uncovered: list[Uncovered],
    missing_isins: int,
    uncertain_count: int,
) -> Performance | None:
    """XIRR, TWR, per-year and per-position returns, with and without the estimated dividends.

    `points` are the valuation points (statement dates, plus today when every position has a
    price). `dividends` is `None` when there is no dividend data. `uncovered` is the full
    ledger's uncovered sells. `None` when there are no flows or no points after the first flow."""
    if not flows or not points:
        return None
    first_flow = min(flow.date for flow in flows)
    # A virtual empty depot the day before the first flow makes the first period like the rest.
    ordered = [ValuePoint(first_flow - timedelta(days=1), ZERO, ZERO)]
    ordered += [point for point in sorted(points, key=lambda p: p.date) if point.date >= first_flow]
    if len(ordered) < 2:
        return None
    last = ordered[-1]
    periods = list(zip(ordered, ordered[1:], strict=False))
    depot_trusted = not uncovered and last.cost is not None

    without = _returns(ordered, flows, [], holdings, adjustments, depot_trusted)
    with_ = (
        None
        if dividends is None
        else _returns(ordered, flows, dividends, holdings, adjustments, depot_trusted)
    )
    cash = [(flow.date, flow.amount) for flow in flows if flow.date <= last.date]
    plain = _index(ordered, cash, [])
    paid = (
        [None] * len(ordered)
        if dividends is None
        else _index(ordered, cash, [(item.date, item.amount) for item in dividends])
    )
    return Performance(
        twr_index=[
            IndexPoint(point.date, with_dividends=a, without_dividends=b)
            for point, a, b in zip(ordered, paid, plain, strict=True)
        ],
        as_of=last.date,
        start=first_flow,
        periods=len(periods),
        longest_period_days=max((b.date - a.date).days for a, b in periods),
        with_dividends=with_,
        without_dividends=without,
        dividend_effect_xirr_pp=None
        if with_ is None
        else difference(with_.xirr_pct, without.xirr_pct),
        dividend_effect_twr_pp=(
            None if with_ is None else difference(with_.twr_pa_pct, without.twr_pa_pct)
        ),
        dividends_missing_isins=missing_isins,
        dividends_uncertain_count=uncertain_count,
    )


def _returns(
    ordered: list[ValuePoint],
    flows: list[CashFlow],
    dividends: list[DividendFlow],
    holdings: list[MarketHolding],
    adjustments: list[Adjustment],
    depot_trusted: bool,
) -> Returns:
    last = ordered[-1]
    cash = [(flow.date, flow.amount) for flow in flows if flow.date <= last.date]
    income = [(item.date, item.amount) for item in dividends if item.date <= last.date]
    span = (last.date - min(day for day, _ in cash)).days

    xirr_pct = None
    if depot_trusted and span >= _DAYS_PER_YEAR:
        xirr_pct = percent(xirr([*cash, *income, (last.date, last.market_value)]))
    twr = _twr(ordered, cash, income)
    return Returns(
        xirr_pct=xirr_pct,
        twr_pct=None if twr is None else twr * HUNDRED,
        twr_pa_pct=_annualise(twr, span),
        per_year=_per_year(ordered, cash, income),
        per_position=_per_position(holdings, flows, dividends, adjustments),
    )


def _period_factor(
    start: ValuePoint,
    end: ValuePoint,
    cash: list[tuple[date, Decimal]],
    income: list[tuple[date, Decimal]],
) -> Decimal | None:
    """`1 + R` of one period, with the Modified Dietz return `R`. `None` if a point has no trusted
    cost, the period has no positive base, or it loses more than everything (the estimate broke
    down; two such periods would multiply to a gain). Each flow `F` (a buy is positive for the
    depot) on day `t` of a period of `T` days has weight `(T - t) / T`:
    `R = (V_end + dividends - V_start - sum F) / (V_start + sum w * F)`. A period in which nothing
    was held and nothing happened has `R = 0`."""
    if start.cost is None or end.cost is None:
        return None
    length = (end.date - start.date).days
    invested = ZERO
    base = start.market_value
    for day, amount in cash:
        if start.date < day <= end.date:
            invested -= amount
            base -= amount * (length - (day - start.date).days) / length
    paid = sum((amount for day, amount in income if start.date < day <= end.date), ZERO)
    if not (invested or paid or start.market_value or end.market_value or base):
        return Decimal("1")
    if base <= 0:
        return None
    factor = 1 + (end.market_value + paid - start.market_value - invested) / base
    return None if factor < 0 else factor


def _twr(
    ordered: list[ValuePoint], cash: list[tuple[date, Decimal]], income: list[tuple[date, Decimal]]
) -> Decimal | None:
    """The linked return of the periods between the points in `ordered`, as a fraction. `None` if
    any period has none (see `_period_factor`)."""
    growth = Decimal("1")
    for start, end in zip(ordered, ordered[1:], strict=False):
        factor = _period_factor(start, end, cash, income)
        if factor is None:
            return None
        growth *= factor
    return growth - 1


def _index(
    ordered: list[ValuePoint], cash: list[tuple[date, Decimal]], income: list[tuple[date, Decimal]]
) -> list[Decimal | None]:
    """The cumulative return as an index: 100 at the first point, then one value per point.
    `None` from the first period without a return onwards."""
    level: Decimal | None = HUNDRED
    levels = [level]
    for start, end in zip(ordered, ordered[1:], strict=False):
        factor = _period_factor(start, end, cash, income)
        level = None if level is None or factor is None else level * factor
        levels.append(level)
    return levels


def _annualise(twr: Decimal | None, span_days: int) -> Decimal | None:
    """A cumulative return as a yearly percentage, only for a span of a year or more."""
    if twr is None or span_days < _DAYS_PER_YEAR or twr <= -1:
        return None
    return Decimal(str((float(1 + twr) ** (_DAYS_PER_YEAR / span_days) - 1) * 100))


def percent(rate: Decimal | None) -> Decimal | None:
    return None if rate is None else rate * HUNDRED


def difference(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    return None if a is None or b is None else a - b


def _boundary(ordered: list[ValuePoint], year: int) -> ValuePoint | None:
    """The newest valuation point in the last week of `year`. A statement may be dated on the
    last trading day, so this is a window and not an exact date."""
    window = [
        point
        for point in ordered
        if date(year, 12, YEAR_END_FIRST_DAY) <= point.date <= date(year, 12, 31)
    ]
    return max(window, key=lambda point: point.date, default=None)


def _per_year(
    ordered: list[ValuePoint], cash: list[tuple[date, Decimal]], income: list[tuple[date, Decimal]]
) -> list[YearReturn]:
    first_year = (ordered[0].date + timedelta(days=1)).year
    last = ordered[-1]
    rows: list[YearReturn] = []
    for year in range(first_year, last.date.year + 1):
        start = ordered[0] if ordered[0].date.year == year else _boundary(ordered, year - 1)
        # The last year is complete when the last point is itself a year-end point.
        partial = year == last.date.year and last.date < date(year, 12, YEAR_END_FIRST_DAY)
        end = last if partial else _boundary(ordered, year)
        if start is None or end is None:
            rows.append(YearReturn(year, None, None, partial, None, None))
            continue
        if start.date == end.date:
            continue
        inside = [point for point in ordered if start.date <= point.date <= end.date]
        twr = _twr(inside, cash, income)
        rows.append(
            YearReturn(
                year=year,
                start=start.date,
                end=end.date,
                partial=partial,
                mwr_pct=_period_mwr_pct(start, end, cash, income),
                twr_pct=None if twr is None else twr * HUNDRED,
            )
        )
    return rows


def _period_mwr_pct(
    start: ValuePoint,
    end: ValuePoint,
    cash: list[tuple[date, Decimal]],
    income: list[tuple[date, Decimal]],
) -> Decimal | None:
    """The XIRR of the value at `start`, the flows after it and the value at `end`, turned into
    the return over the whole span: for a full year it equals the yearly rate."""
    if start.cost is None or end.cost is None:
        return None
    flows = [(start.date, -start.market_value), (end.date, end.market_value)]
    flows += [(day, amount) for day, amount in [*cash, *income] if start.date < day <= end.date]
    rate = xirr(flows)
    if rate is None:
        return None
    first = min(day for day, amount in flows if amount != 0)
    span = (end.date - first).days
    return Decimal(str((float(1 + rate) ** (span / _DAYS_PER_YEAR) - 1) * 100))


def _per_position(
    holdings: list[MarketHolding],
    flows: list[CashFlow],
    dividends: list[DividendFlow],
    adjustments: list[Adjustment],
) -> list[PositionReturn]:
    """XIRR of each current holding: every flow of the ISIN and the ISINs it was renamed from,
    its dividends up to `value_date`, and its market value on `value_date`. `None` if a trade came
    after `value_date`: the value then does not match the flows."""
    rows: list[PositionReturn] = []
    for holding in holdings:
        xirr_pct = None
        if (
            holding.cost is not None
            and holding.market_value is not None
            and holding.value_date is not None
        ):
            end = holding.value_date
            family = lineage(adjustments, holding.isin)
            trades = [(f.date, f.amount) for f in flows if f.isin in family]
            income = [(d.date, d.amount) for d in dividends if d.isin in family and d.date <= end]
            if trades and max(day for day, _ in trades) <= end:
                items = [*trades, *income]
                first = min(day for day, _ in items)
                if (end - first).days >= _DAYS_PER_YEAR:
                    xirr_pct = percent(xirr([*items, (end, holding.market_value)]))
        rows.append(PositionReturn(isin=holding.isin, name=holding.name, xirr_pct=xirr_pct))
    return rows
