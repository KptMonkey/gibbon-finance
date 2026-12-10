from datetime import date
from decimal import Decimal

import pytest

from gibbon_finance.analytics.goal import Projection, Scenario, add_months, cagr, progress, project
from gibbon_finance.analytics.performance import Performance, Returns, YearReturn
from gibbon_finance.goals.config import Goal

D = Decimal
CENT = D("0.01")
AS_OF = date(2026, 10, 30)


def cents(value: Decimal | None) -> Decimal:
    assert value is not None
    return value.quantize(CENT)


def year(number: int, twr: str, partial: bool = False, start: date | None = None) -> YearReturn:
    return YearReturn(
        year=number,
        start=start or date(number - 1, 12, 31),
        end=date(number, 10, 30) if partial else date(number, 12, 31),
        partial=partial,
        mwr_pct=None,
        twr_pct=D(twr),
    )


def performance(*years: YearReturn) -> Performance:
    return Performance(
        as_of=AS_OF,
        start=date(2021, 3, 31),
        periods=1,
        longest_period_days=1000,
        with_dividends=None,
        without_dividends=Returns(None, None, None, list(years), []),
        dividend_effect_xirr_pp=None,
        dividend_effect_twr_pp=None,
        dividends_missing_isins=0,
        dividends_uncertain_count=0,
    )


def two_years() -> Performance:
    return performance(year(2022, "5"), year(2023, "5"))


def base(result: Projection) -> Scenario:
    assert result.unavailable is None
    return result.scenarios[1]


def close(actual: Decimal, expected: float) -> bool:
    return abs(float(actual) - expected) < 1e-9


def test_p1_a_typed_rate_compounds_yearly() -> None:
    goal = Goal(target=D(10**9), rate_pct=D(10))

    result = project(goal, AS_OF, D(1000), two_years())

    assert [cents(point.value) for point in base(result).points[:3]] == [
        D("1000.00"),
        D("1100.00"),
        D("1210.00"),
    ]
    assert [point.date for point in base(result).points[:3]] == [
        AS_OF,
        date(2027, 10, 30),
        date(2028, 10, 30),
    ]


def test_p2_a_monthly_contribution_without_growth() -> None:
    goal = Goal(target=D(10**9), rate_pct=D(0), monthly=D(100))

    result = project(goal, AS_OF, D(0), two_years())

    assert cents(base(result).points[1].value) == D("1200.00")


def test_p3_the_contribution_is_added_after_the_growth() -> None:
    rate = (D("1.01") ** 12 - 1) * 100  # a monthly factor of exactly 1.01
    goal = Goal(target=D(10**9), rate_pct=rate, monthly=D(100))

    result = project(goal, AS_OF, D(0), two_years())

    assert cents(base(result).points[1].value) == D("1268.25")


def test_p4_the_reach_date_is_the_first_month_at_or_above_the_target() -> None:
    goal = Goal(target=D(1200), rate_pct=D(10))

    result = project(goal, AS_OF, D(1000), two_years())

    assert base(result).reach_date == add_months(AS_OF, 23)
    far = project(Goal(target=D(10**9), rate_pct=D(10)), AS_OF, D(1000), two_years())
    assert base(far).reach_date is None


def test_a_value_already_at_the_target_reaches_it_today() -> None:
    result = project(Goal(target=D(500), rate_pct=D(1)), AS_OF, D(500), two_years())

    assert base(result).reach_date == AS_OF


def test_p5_inflation_gives_the_value_in_todays_money() -> None:
    goal = Goal(target=D(10**9), rate_pct=D(0), inflation_pct=D(10))

    result = project(goal, AS_OF, D(1000), two_years())

    point = base(result).points[1]
    assert point.real_value is not None
    assert cents(point.real_value) == D("909.09")
    assert result.inflation_pct == D(10)


def test_p5_without_inflation_nothing_is_real() -> None:
    goal = Goal(target=D(1200), rate_pct=D(10), target_date=date(2028, 10, 30))

    result = project(goal, AS_OF, D(1000), two_years())

    scenario = base(result)
    assert all(point.real_value is None for point in scenario.points)
    assert scenario.reach_date_real is None
    assert scenario.value_at_target_real is None
    assert scenario.on_time_real is None


def test_the_real_reach_date_is_later_than_the_nominal_one() -> None:
    goal = Goal(target=D(1200), rate_pct=D(10), inflation_pct=D(5))

    scenario = base(project(goal, AS_OF, D(1000), two_years()))

    assert scenario.reach_date is not None and scenario.reach_date_real is not None
    assert scenario.reach_date_real > scenario.reach_date


def test_p6_the_compound_average() -> None:
    assert close(cagr([D(20), D(-10)]), (1.08**0.5 - 1) * 100)
    assert close(cagr([D(5)]), 5)


def test_p7_odd_count_the_middle_year_is_in_neither_half() -> None:
    first_year = year(2021, "-40", start=date(2021, 3, 31))
    result = project(
        Goal(target=D(10**9)),
        AS_OF,
        D(1000),
        performance(
            first_year, year(2022, "-10"), year(2023, "5"), year(2024, "20"), year(2025, "50", True)
        ),
    )

    pessimistic, middle, optimistic = result.scenarios
    assert [item.name for item in result.scenarios] == ["pessimistic", "base", "optimistic"]
    assert close(middle.rate_pct, ((0.9 * 1.05 * 1.2) ** (1 / 3) - 1) * 100)
    assert close(pessimistic.rate_pct, -10)
    assert close(optimistic.rate_pct, 20)
    assert result.rate_source == "years"
    assert result.years_used == [2022, 2023, 2024]
    assert result.lower_years == [2022]
    assert result.upper_years == [2024]


def test_p8_even_count_halves_are_compound_averages() -> None:
    years = [year(2022, "-10"), year(2023, "5"), year(2024, "20"), year(2025, "10")]

    result = project(Goal(target=D(10**9)), AS_OF, D(1000), performance(*years))

    pessimistic, _, optimistic = result.scenarios
    assert close(pessimistic.rate_pct, ((0.9 * 1.05) ** 0.5 - 1) * 100)
    assert close(optimistic.rate_pct, ((1.1 * 1.2) ** 0.5 - 1) * 100)
    assert result.lower_years == [2022, 2023]
    assert result.upper_years == [2024, 2025]


def test_p8_a_typed_rate_stays_inside_the_band() -> None:
    years = [year(2022, "-10"), year(2023, "5"), year(2024, "20"), year(2025, "10")]

    high = project(Goal(target=D(10**9), rate_pct=D(25)), AS_OF, D(1000), performance(*years))
    low = project(Goal(target=D(10**9), rate_pct=D(-5)), AS_OF, D(1000), performance(*years))

    assert high.rate_source == "typed"
    assert [item.rate_pct for item in high.scenarios][2] == D(25)
    assert base(high).rate_pct == D(25)
    assert [item.rate_pct for item in low.scenarios][0] == D(-5)


@pytest.mark.parametrize("typed", [None, D(6)])
def test_p8_fewer_than_two_full_years_is_unavailable(typed: Decimal | None) -> None:
    goal = Goal(target=D(1000), rate_pct=typed)

    for performed in (performance(year(2023, "5")), None):
        result = project(goal, AS_OF, D(100), performed)
        assert result.unavailable == "few_years"
        assert result.scenarios == []
        assert result.rate_source is None
        assert result.start_value == D(100)


def test_a_year_that_starts_in_the_year_or_is_unknown_is_not_a_full_year() -> None:
    odd = YearReturn(2023, date(2023, 2, 1), date(2023, 12, 31), False, None, D(5))
    unknown = YearReturn(2024, date(2023, 12, 31), date(2024, 12, 31), False, None, None)

    result = project(
        Goal(target=D(1000)), AS_OF, D(100), performance(odd, unknown, year(2022, "5"))
    )

    assert result.unavailable == "few_years"


def test_p9_the_value_on_the_target_date_and_whether_it_is_in_time() -> None:
    target_date = date(2028, 10, 30)
    in_time = project(
        Goal(target=D(1200), rate_pct=D(10), target_date=target_date), AS_OF, D(1000), two_years()
    )
    late = project(
        Goal(target=D(1300), rate_pct=D(10), target_date=target_date), AS_OF, D(1000), two_years()
    )

    assert base(in_time).value_at_target == base(in_time).points[2].value
    assert base(in_time).on_time is True
    assert base(late).on_time is False
    assert in_time.target_date_passed is False


def test_p9_a_target_date_in_the_past() -> None:
    goal = Goal(target=D(1200), rate_pct=D(10), target_date=date(2026, 10, 29))

    scenario = base(project(goal, AS_OF, D(1000), two_years()))

    assert project(goal, AS_OF, D(1000), two_years()).target_date_passed is True
    assert scenario.value_at_target is None
    assert scenario.on_time is None


def test_a_target_date_today_has_not_passed() -> None:
    goal = Goal(target=D(1200), rate_pct=D(10), target_date=AS_OF)

    result = project(goal, AS_OF, D(1000), two_years())

    assert result.target_date_passed is False
    assert base(result).value_at_target == D(1000)
    assert base(result).on_time is False


def test_p9_without_a_target_date_nothing_is_in_time_or_late() -> None:
    scenario = base(project(Goal(target=D(1200), rate_pct=D(10)), AS_OF, D(1000), two_years()))

    assert scenario.on_time is None
    assert scenario.value_at_target is None


def test_the_value_at_a_target_date_beyond_fifty_years_is_unknown() -> None:
    goal = Goal(target=D(10**9), rate_pct=D(1), target_date=date(2090, 1, 1))

    result = project(goal, AS_OF, D(1000), two_years())

    assert base(result).value_at_target is None
    assert result.horizon_years == 50
    assert result.target_date_passed is False


def test_p10_add_months_clamps_to_the_last_day() -> None:
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2026, 11, 30), 3) == date(2027, 2, 28)
    assert add_months(date(2026, 12, 15), 1) == date(2027, 1, 15)


def test_p10_the_horizon_covers_the_target_date() -> None:
    goal = Goal(target=D(10**9), rate_pct=D(1), years=5, target_date=date(2033, 12, 30))

    result = project(goal, AS_OF, D(1000), two_years())

    assert result.horizon_years == 8
    assert len(base(result).points) == 9


def test_the_horizon_is_the_years_when_the_target_date_is_sooner() -> None:
    goal = Goal(target=D(10**9), rate_pct=D(1), years=5, target_date=date(2028, 1, 1))

    result = project(goal, AS_OF, D(1000), two_years())

    assert result.horizon_years == 5
    assert len(base(result).points) == 6


def pictures(count: int) -> list[str]:
    return [f"{i:032x}.png" for i in range(count)]


@pytest.mark.parametrize(
    ("target", "count", "value", "index", "next_amount"),
    [
        # 3 pictures: from 0, 75000 and 150000.
        (150000, 3, "0", 0, "75000"),
        (150000, 3, "74999.99", 0, "75000"),
        (150000, 3, "75000", 1, "150000"),
        (150000, 3, "149999.99", 1, "150000"),
        (150000, 3, "150000", 2, None),
        (150000, 3, "225000", 2, None),
        # 4 pictures: from 0, 50000, 100000 and 150000.
        (150000, 4, "50000", 1, "100000"),
        # 11 pictures: one every 10 %.
        (100000, 11, "55000", 5, "60000"),
        # One picture always shows.
        (150000, 1, "0", 0, None),
        (150000, 1, "200000", 0, None),
        (150000, 3, "-100", 0, "75000"),
    ],
)
def test_the_picture_of_a_value(
    target: int, count: int, value: str, index: int, next_amount: str | None
) -> None:
    goal = Goal(target=D(target), images=pictures(count))

    result = progress(goal, D(value))

    assert result.image_count == count
    assert result.image_index == index
    assert result.image == goal.images[index]
    assert result.next_image_amount == (None if next_amount is None else D(next_amount))


def test_progress_and_reached_against_the_target() -> None:
    goal = Goal(target=D(150000), images=pictures(3))

    below, at = progress(goal, D("149999.99")), progress(goal, D(150000))

    assert below.reached is False
    assert at.reached is True
    assert at.progress_pct == D(100)
    assert progress(goal, D(225000)).progress_pct == D(150)


def test_without_pictures_there_is_only_progress() -> None:
    result = progress(Goal(target=D(500000)), D(55000))

    assert result.image_count == 0
    assert result.image_index is None
    assert result.image is None
    assert result.next_image_amount is None
    assert result.progress_pct == D(11)
    assert result.reached is False


def test_a_case_pulled_to_a_typed_base_says_so() -> None:
    goal = Goal(target=D(10**9), rate_pct=D(-10))

    result = project(goal, AS_OF, D(1000), performance(year(2022, "5"), year(2023, "20")))

    pessimistic, middle, optimistic = result.scenarios
    assert pessimistic.rate_pct == D(-10) and pessimistic.held_at_base is True
    assert middle.held_at_base is False
    assert optimistic.held_at_base is False


def test_a_projection_beyond_any_figure_is_held_at_a_ceiling() -> None:
    # The best half of the years grows 1 000 000 % a year: the cases would pass 1e26, which no
    # response can show.
    goal = Goal(target=D(10**12), rate_pct=D(100), monthly=D(10**7), years=50)

    result = project(
        goal, AS_OF, D(10**9), performance(year(2022, "1000000"), year(2023, "1000000"))
    )

    for scenario in result.scenarios:
        assert all(point.value <= D(10**20) for point in scenario.points)
    assert result.scenarios[2].points[-1].value == D(10**20)
