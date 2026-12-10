"""The goal: how far the depot value is from the target, which of the user's pictures that shows,
and where the value goes if the past continues.
The projection grows the value month by month in three cases (pessimistic, base, optimistic),
whose rates are compound averages of the user's own full calendar years of time-weighted return.
It is an extrapolation, not a forecast, and before tax. Exact Decimal, no rounding: the API
rounds. Reading goal.json is `gibbon_finance.goals`' job."""

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_FLOOR, Decimal
from typing import Literal

from gibbon_finance.analytics.performance import YEAR_END_FIRST_DAY, Performance, YearReturn
from gibbon_finance.analytics.portfolio import HUNDRED
from gibbon_finance.goals.config import MAX_YEARS, Goal

UnavailableCode = Literal["few_years"]
RateSource = Literal["typed", "years"]
ScenarioName = Literal["pessimistic", "base", "optimistic"]

_ZERO = Decimal(0)
_ONE = Decimal(1)
_MONTHS_PER_YEAR = 12
# The search for the month the goal is reached runs this long, whatever the chart horizon.
_MAX_MONTHS = MAX_YEARS * _MONTHS_PER_YEAR
_MIN_YEARS = 2
# No projected value goes above this. The rates of the cases come from the user's own years, so
# they are not bounded, and a response cannot show a figure of 26 digits. The goal's target is far
# below it, so reach dates and "on time" are unaffected.
_CEILING = Decimal(10) ** 20


@dataclass(frozen=True)
class ScenarioPoint:
    date: date
    value: Decimal
    # The value in today's money; None without an inflation rate.
    real_value: Decimal | None


@dataclass(frozen=True)
class Scenario:
    name: ScenarioName
    # Yearly, in percent.
    rate_pct: Decimal
    # True when this half's own average was on the wrong side of the base, so the base is used.
    # Only a typed base can do that.
    held_at_base: bool
    # One point per 12 months from `Projection.as_of` to the horizon.
    points: list[ScenarioPoint]
    # The first month end on which the value reaches the target; None within 50 years.
    reach_date: date | None
    reach_date_real: date | None
    # The value on the target date; None without a target date, after it has passed, or beyond 50
    # years.
    value_at_target: Decimal | None
    value_at_target_real: Decimal | None
    # Whether the target is reached on or before the target date; None without a target date, or
    # after it has passed.
    on_time: bool | None
    on_time_real: bool | None


@dataclass(frozen=True)
class Projection:
    as_of: date
    start_value: Decimal
    unavailable: UnavailableCode | None
    rate_source: RateSource | None
    # The calendar years the rates come from, ascending.
    years_used: list[int]
    # The worse and the better half of those years; with an odd count the middle year is in neither.
    lower_years: list[int]
    upper_years: list[int]
    monthly: Decimal
    horizon_years: int
    inflation_pct: Decimal | None
    target: Decimal
    target_date: date | None
    target_date_passed: bool
    # [pessimistic, base, optimistic]; empty when unavailable.
    scenarios: list[Scenario]


@dataclass(frozen=True)
class GoalProgress:
    target: Decimal
    target_date: date | None
    # The value as a share of the target; not clamped.
    progress_pct: Decimal
    reached: bool
    image_count: int
    # 0-based: the picture the value shows, and its file name. None without pictures.
    image_index: int | None
    image: str | None
    # The value from which the next picture shows; None when there is no next one.
    next_image_amount: Decimal | None


def add_months(day: date, months: int) -> date:
    """The same day of the month `months` later, or the month's last day if it is shorter."""
    index = day.year * _MONTHS_PER_YEAR + day.month - 1 + months
    year, month = divmod(index, _MONTHS_PER_YEAR)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def cagr(rates_pct: list[Decimal]) -> Decimal:
    """The compound average yearly rate, in percent: the rate that reproduces the same growth
    over the same number of years. +20 % and -10 % give 3.9 %, not 5 %."""
    growth = _ONE
    for rate in rates_pct:
        growth *= _ONE + rate / HUNDRED
    return (growth ** (_ONE / len(rates_pct)) - _ONE) * HUNDRED


def project(goal: Goal, as_of: date, value: Decimal, performance: Performance | None) -> Projection:
    """Grow `value` from `as_of` in three cases.

    The base rate is `goal.rate_pct`, else the compound average of the full years; the
    pessimistic and optimistic rates are those of the worse and the better half of the years,
    kept on their side of the base. Each month the value grows by the monthly factor, then
    `goal.monthly` is added. Fewer than two full years gives no cases."""
    years = _full_years(performance)
    passed = goal.target_date is not None and goal.target_date < as_of
    months_to_target = (
        _months_between(as_of, goal.target_date)
        if goal.target_date is not None and not passed
        else None
    )
    horizon = _horizon_years(goal, as_of)

    def result(
        unavailable: UnavailableCode | None,
        source: RateSource | None,
        lower: list[int],
        upper: list[int],
        scenarios: list[Scenario],
    ) -> Projection:
        return Projection(
            as_of=as_of,
            start_value=value,
            unavailable=unavailable,
            rate_source=source,
            years_used=sorted(item.year for item in years),
            lower_years=sorted(lower),
            upper_years=sorted(upper),
            monthly=goal.monthly,
            horizon_years=horizon,
            inflation_pct=goal.inflation_pct,
            target=goal.target,
            target_date=goal.target_date,
            target_date_passed=passed,
            scenarios=scenarios,
        )

    if len(years) < _MIN_YEARS:
        return result("few_years", None, [], [], [])

    ranked = sorted(years, key=lambda item: (_rate(item), item.year))
    half = len(ranked) // 2
    lower, upper = ranked[:half], ranked[len(ranked) - half :]
    base = cagr([_rate(item) for item in years]) if goal.rate_pct is None else goal.rate_pct
    worse = cagr([_rate(item) for item in lower])
    better = cagr([_rate(item) for item in upper])
    # (case, rate, held at the base)
    rates: list[tuple[ScenarioName, Decimal, bool]] = [
        ("pessimistic", min(worse, base), worse > base),
        ("base", base, False),
        ("optimistic", max(better, base), better < base),
    ]
    scenarios = [
        _scenario(name, rate, held, goal, as_of, value, horizon, months_to_target)
        for name, rate, held in rates
    ]
    source: RateSource = "typed" if goal.rate_pct is not None else "years"
    return result(None, source, [i.year for i in lower], [i.year for i in upper], scenarios)


def progress(goal: Goal, value: Decimal) -> GoalProgress:
    """Where `value` stands against the target, and the picture that goes with it. N pictures make
    N - 1 equal steps: the first shows from 0, the last only once the target is reached."""
    count = len(goal.images)
    # One picture has no steps: it always shows.
    steps = max(count - 1, 0)
    index = None
    next_amount = None
    if count:
        step = int((value * steps / goal.target).to_integral_value(rounding=ROUND_FLOOR))
        index = min(max(step, 0), steps)
        if index < steps:
            next_amount = goal.target * (index + 1) / steps
    return GoalProgress(
        target=goal.target,
        target_date=goal.target_date,
        progress_pct=value / goal.target * HUNDRED,
        reached=value >= goal.target,
        image_count=count,
        image_index=index,
        image=None if index is None else goal.images[index],
        next_image_amount=next_amount,
    )


def _full_years(performance: Performance | None) -> list[YearReturn]:
    """The calendar years with a yearly return: complete, between two year-end points, and with a
    trusted cost. Without dividends: they leave the depot as cash."""
    if performance is None:
        return []
    return [
        item
        for item in performance.without_dividends.per_year
        if not item.partial
        and item.twr_pct is not None
        and item.start is not None
        and item.start.year == item.year - 1
        and item.start.month == 12
        and item.start.day >= YEAR_END_FIRST_DAY
    ]


def _rate(item: YearReturn) -> Decimal:
    assert item.twr_pct is not None  # `_full_years` keeps only years with one
    return item.twr_pct


def _months_between(start: date, end: date) -> int:
    """The whole months from `start` to `end` (not before it), rounded down."""
    months = (end.year - start.year) * _MONTHS_PER_YEAR + end.month - start.month
    while months and add_months(start, months) > end:
        months -= 1
    return months


def _horizon_years(goal: Goal, as_of: date) -> int:
    """`goal.years`, extended to cover the target date in whole years, at most 50."""
    years = goal.years
    if goal.target_date is not None and goal.target_date > as_of:
        months = _months_between(as_of, goal.target_date)
        if add_months(as_of, months) < goal.target_date:
            months += 1
        years = max(years, -(-months // _MONTHS_PER_YEAR))
    return min(years, MAX_YEARS)


def _scenario(
    name: ScenarioName,
    rate_pct: Decimal,
    held_at_base: bool,
    goal: Goal,
    as_of: date,
    value: Decimal,
    horizon: int,
    months_to_target: int | None,
) -> Scenario:
    growth = (_ONE + rate_pct / HUNDRED) ** (_ONE / _MONTHS_PER_YEAR)
    deflator = (
        None
        if goal.inflation_pct is None
        else (_ONE + goal.inflation_pct / HUNDRED) ** (_ONE / _MONTHS_PER_YEAR)
    )
    nominal: list[Decimal] = []
    real: list[Decimal] = []
    current, discount = value, _ONE
    for month in range(_MAX_MONTHS + 1):
        if month:
            current = min(current * growth + goal.monthly, _CEILING)
            discount = discount if deflator is None else discount * deflator
        nominal.append(current)
        if deflator is not None:
            real.append(current / discount)

    def reach(values: list[Decimal]) -> date | None:
        month = next((k for k, amount in enumerate(values) if amount >= goal.target), None)
        return None if month is None else add_months(as_of, month)

    def at_target(values: list[Decimal]) -> Decimal | None:
        if months_to_target is None or months_to_target > _MAX_MONTHS:
            return None
        return values[months_to_target]

    def on_time(reached: date | None) -> bool | None:
        if goal.target_date is None or months_to_target is None:
            return None
        return reached is not None and reached <= goal.target_date

    reach_nominal = reach(nominal)
    reach_real = reach(real) if deflator is not None else None
    points = [
        ScenarioPoint(
            date=add_months(as_of, month),
            value=nominal[month],
            real_value=real[month] if deflator is not None else None,
        )
        for month in range(0, horizon * _MONTHS_PER_YEAR + 1, _MONTHS_PER_YEAR)
    ]
    return Scenario(
        name=name,
        rate_pct=rate_pct,
        held_at_base=held_at_base,
        points=points,
        reach_date=reach_nominal,
        reach_date_real=reach_real,
        value_at_target=at_target(nominal),
        value_at_target_real=at_target(real) if deflator is not None else None,
        on_time=on_time(reach_nominal),
        on_time_real=on_time(reach_real) if deflator is not None else None,
    )
