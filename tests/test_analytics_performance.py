from dataclasses import replace
from datetime import date
from decimal import Decimal

from builders import ISIN, d

from gibbon_finance.analytics.market import DividendFlow, MarketHolding
from gibbon_finance.analytics.performance import Performance, performance, xirr
from gibbon_finance.analytics.portfolio import ValuePoint
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.ledger.cashflows import CashFlow
from gibbon_finance.ledger.fifo import Uncovered


def close(actual: Decimal | None, expected: float) -> bool:
    return actual is not None and abs(float(actual) - expected) < 1e-9


def test_x1_one_year_gain() -> None:
    flows = [(date(2021, 1, 1), d("-1000")), (date(2022, 1, 1), d("1100"))]
    assert close(xirr(flows), 0.1)


def test_x2_two_buys() -> None:
    flows = [
        (date(2021, 1, 1), d("-1000")),
        (date(2022, 1, 1), d("-1000")),
        (date(2023, 1, 1), d("2310")),  # 1000 * 1.1**2 + 1000 * 1.1
    ]
    assert close(xirr(flows), 0.1)


def test_x3_leap_year_uses_actual_365() -> None:
    flows = [(date(2024, 1, 1), d("-1000")), (date(2025, 1, 1), d("1100"))]  # 366 days
    assert close(xirr(flows), 1.1 ** (365 / 366) - 1)


def test_x4_loss() -> None:
    flows = [(date(2021, 1, 1), d("-1000")), (date(2022, 1, 1), d("900"))]
    assert close(xirr(flows), -0.1)


def test_x5_only_negative_flows() -> None:
    flows = [(date(2021, 1, 1), d("-1000")), (date(2022, 1, 1), d("-5"))]
    assert xirr(flows) is None


def test_x6_single_flow() -> None:
    assert xirr([(date(2021, 1, 1), d("-1000"))]) is None


def test_x7_empty() -> None:
    assert xirr([]) is None


def test_unsorted_flows_and_shared_dates() -> None:
    flows = [
        (date(2022, 1, 1), d("1100")),
        (date(2021, 1, 1), d("-400")),
        (date(2021, 1, 1), d("-600")),
    ]
    assert close(xirr(flows), 0.1)


def test_no_root_in_bracket() -> None:
    # 1000 out, 0.05 back after one year is -99.995 %, below the lower bound of -99.99 %.
    flows = [(date(2021, 1, 1), d("-1000")), (date(2022, 1, 1), d("0.05"))]
    assert xirr(flows) is None


def test_a_rate_above_1000_percent_is_found() -> None:
    # 1000 out, 100000 back after one year is +9900 %.
    flows = [(date(2021, 1, 1), d("-1000")), (date(2022, 1, 1), d("100000"))]
    result = xirr(flows)
    assert result is not None
    assert abs(float(result) - 99) < 1e-6


def test_a_ten_percent_gain_in_a_week() -> None:
    flows = [(date(2021, 1, 1), d("-1000")), (date(2021, 1, 8), d("1100"))]
    result = xirr(flows)
    assert result is not None
    assert abs(float(result) - (1.1 ** (365 / 7) - 1)) / float(result) < 1e-9


OTHER = "US5949181045"
NEW_ISIN = "USEXAMPLE916"


def point(day: date, value: str, cost: str | None = "0") -> ValuePoint:
    return ValuePoint(day, d(value), None if cost is None else d(cost))


def flow(day: date, amount: str, isin: str = ISIN) -> CashFlow:
    return CashFlow(date=day, isin=isin, source_id="x", amount=d(amount))


def holding(isin: str, value: str, day: date, name: str = "Test") -> MarketHolding:
    return MarketHolding(
        isin=isin,
        name=name,
        qty=d("1"),
        cost=d("1"),
        market_value=d(value),
        value_source="price",
        value_date=day,
        statement_value=None,
        gain=None,
        gain_pct=None,
        weight_pct=None,
    )


def run(
    points: list[ValuePoint],
    flows: list[CashFlow],
    dividends: list[DividendFlow] | None = None,
    holdings: list[MarketHolding] | None = None,
    adjustments: list[Adjustment] | None = None,
    uncovered: list[Uncovered] | None = None,
) -> Performance:
    result = performance(
        points, flows, dividends, holdings or [], adjustments or [], uncovered or [], 0, 0
    )
    assert result is not None
    return result


def near(actual: Decimal | None, expected: Decimal, tolerance: str = "1e-20") -> bool:
    return actual is not None and abs(actual - expected) < Decimal(tolerance)


def test_t1_two_periods_with_and_without_a_dividend() -> None:
    flows = [flow(date(2021, 1, 1), "-1000"), flow(date(2021, 6, 30), "-500")]
    points = [point(date(2021, 3, 31), "1100"), point(date(2021, 6, 30), "1710")]
    dividends = [DividendFlow(date(2021, 5, 4), ISIN, d("11"))]

    result = run(points, flows, dividends)

    # Period 1: 2020-12-31 -> 2021-03-31, T = 90, buy at t = 1, w = 89/90:
    # R1 = 100 / (1000 * 89/90) = 9/89.
    # Period 2: T = 91, the buy on the last day has w = 0: R2 = (1710 - 1100 - 500) / 1100 = 0.1.
    # TWR = (98/89) * 1.1 - 1 = 18.8/89. With the dividend R2 = 0.11 and TWR = 19.78/89.
    assert near(result.without_dividends.twr_pct, d("18.8") / 89 * 100)
    assert result.with_dividends is not None
    assert near(result.with_dividends.twr_pct, d("19.78") / 89 * 100)
    assert result.without_dividends.twr_pa_pct is None  # under a year
    assert result.dividend_effect_twr_pp is None
    assert result.periods == 2
    assert result.longest_period_days == 91
    assert result.as_of == date(2021, 6, 30)
    assert result.start == date(2021, 1, 1)


def test_t2_a_buy_in_the_middle_of_a_period() -> None:
    flows = [flow(date(2021, 1, 1), "-1000"), flow(date(2021, 5, 1), "-500")]
    points = [point(date(2021, 4, 1), "1000"), point(date(2021, 7, 1), "1600")]

    result = run(points, flows)

    # Period 1: R1 = (1000 - 1000) / base = 0.
    # Period 2: T = 91, the buy is on day 30, w = 61/91.
    # R2 = (1600 - 1000 - 500) / (1000 + 500 * 61/91) = 100 * 91 / (91000 + 30500) = 91/1215.
    assert near(result.without_dividends.twr_pct, d(91) / 1215 * 100)


def test_t3_a_sell_in_a_period() -> None:
    flows = [flow(date(2021, 1, 1), "-1000"), flow(date(2021, 5, 1), "400")]
    points = [point(date(2021, 3, 31), "1000"), point(date(2021, 6, 30), "700")]

    result = run(points, flows)

    # Period 2: T = 91, the sell is on day 31, w = 60/91, F = -400.
    # R2 = (700 - 1000 + 400) / (1000 - 400 * 60/91) = 100 * 91 / (91000 - 24000) = 91/670.
    assert near(result.without_dividends.twr_pct, d(91) / 670 * 100)


def test_t4_an_untrusted_point_blanks_the_twr_of_its_year_only() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [
        point(date(2021, 6, 30), "1050", None),
        point(date(2021, 12, 31), "1100", "1000"),
        point(date(2022, 6, 30), "1150", "1000"),
        point(date(2022, 12, 31), "1210", "1000"),
    ]

    result = run(points, flows).without_dividends

    assert result.twr_pct is None
    rows = {row.year: row for row in result.per_year}
    assert rows[2021].twr_pct is None
    assert rows[2022].twr_pct is not None
    assert rows[2021].mwr_pct is not None


def test_y1_year_rows_use_the_newest_point_in_the_last_week() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [
        point(date(2021, 12, 31), "1100"),
        point(date(2022, 12, 30), "1210"),
        point(date(2023, 3, 31), "1300"),
    ]

    rows = run(points, flows).without_dividends.per_year

    assert [(r.year, r.start, r.end, r.partial) for r in rows] == [
        (2021, date(2020, 12, 31), date(2021, 12, 31), False),
        (2022, date(2021, 12, 31), date(2022, 12, 30), False),
        (2023, date(2022, 12, 30), date(2023, 3, 31), True),
    ]
    # A full year from 1000 to 1100 is 10 %; the flow is on day 1 of the span.
    assert near(rows[0].mwr_pct, d(10), "1e-6")
    assert near(rows[1].mwr_pct, d(10), "1e-6")


def test_y1_a_short_partial_year_has_a_money_weighted_figure() -> None:
    flows = [flow(date(2022, 1, 1), "-1000")]
    points = [point(date(2022, 1, 8), "1100")]

    (row,) = run(points, flows).without_dividends.per_year

    # 10 % in seven days is over 1000 % a year, but the figure is the return over the span.
    assert near(row.mwr_pct, d(10), "1e-6")


def test_y1_a_last_point_at_the_year_end_is_not_partial() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [point(date(2021, 12, 31), "1100")]

    (row,) = run(points, flows).without_dividends.per_year

    assert (row.year, row.partial) == (2021, False)


def test_y1_a_year_without_a_boundary_has_no_figures() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [point(date(2021, 12, 31), "1100"), point(date(2023, 12, 31), "1300")]

    rows = {r.year: r for r in run(points, flows).without_dividends.per_year}

    # 2022 has no end point and 2023 has no start point.
    for year in (2022, 2023):
        row = rows[year]
        assert (row.start, row.end, row.mwr_pct, row.twr_pct) == (None, None, None, None)


def test_a_year_whose_start_is_its_end_is_left_out() -> None:
    flows = [flow(date(2021, 12, 28), "-1000")]
    points = [point(date(2022, 3, 31), "1010")]

    rows = run(points, flows).without_dividends.per_year

    assert [r.year for r in rows] == [2022]


def test_depot_xirr_and_twr_p_a_over_two_years() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [point(date(2023, 1, 1), "1210", "1000")]

    result = run(points, flows)

    assert near(result.without_dividends.xirr_pct, d(10), "1e-6")
    # Modified Dietz weights the day-1 buy by 730/731, so it is close to 10 % but not equal.
    assert near(result.without_dividends.twr_pa_pct, d(10), "0.05")


def test_p1_position_xirr() -> None:
    flows = [
        flow(date(2021, 1, 1), "-1000"),
        flow(date(2022, 9, 1), "-500", OTHER),
    ]
    points = [point(date(2023, 1, 1), "1730", "1500")]
    holdings = [
        holding(ISIN, "1210", date(2023, 1, 1), "Old"),
        holding(OTHER, "520", date(2023, 1, 1), "Young"),
    ]

    rows = run(points, flows, holdings=holdings).without_dividends.per_position

    # 1000 -> 1210 over exactly 730 days is 10 % a year; the other is younger than a year.
    assert near(rows[0].xirr_pct, d(10), "1e-6")
    assert rows[1].xirr_pct is None


def test_p1_a_trade_after_the_value_date_gives_no_position_xirr() -> None:
    flows = [
        flow(date(2021, 1, 1), "-1000"),
        flow(date(2023, 6, 1), "-1000"),
    ]
    points = [point(date(2023, 1, 1), "1210", "1000")]
    holdings = [holding(ISIN, "1210", date(2023, 1, 1))]

    rows = run(points, flows, holdings=holdings).without_dividends.per_position

    assert rows[0].xirr_pct is None


def test_p1_a_dividend_after_the_value_date_is_left_out() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    dividends = [DividendFlow(date(2023, 6, 1), ISIN, d("500"))]
    points = [point(date(2023, 1, 1), "1210", "1000")]
    holdings = [holding(ISIN, "1210", date(2023, 1, 1))]

    result = run(points, flows, dividends, holdings)

    assert near(result.with_dividends.per_position[0].xirr_pct, d(10), "1e-6")  # type: ignore[union-attr]


def test_p1_a_renamed_holding_includes_the_old_isin() -> None:
    flows = [flow(date(2021, 1, 1), "-1000", OTHER)]
    points = [point(date(2023, 1, 1), "1210", "1000")]
    adjustments = [
        Adjustment(
            kind=AdjustmentKind.ISIN_CHANGE,
            date=date(2022, 1, 3),
            isin=OTHER,
            new_isin=NEW_ISIN,
            note="renamed",
        )
    ]

    rows = run(
        points,
        flows,
        holdings=[holding(NEW_ISIN, "1210", date(2023, 1, 1))],
        adjustments=adjustments,
    ).without_dividends.per_position

    assert near(rows[0].xirr_pct, d(10), "1e-6")


def test_p1_a_holding_without_a_trusted_cost_has_no_xirr() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [point(date(2023, 1, 1), "1210", "1000")]
    untrusted = replace(holding(ISIN, "1210", date(2023, 1, 1)), cost=None)

    rows = run(points, flows, holdings=[untrusted]).without_dividends.per_position

    assert rows[0].xirr_pct is None


def test_d1_no_dividend_data_gives_no_with_figure() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [point(date(2023, 1, 1), "1210", "1000")]

    result = run(points, flows, dividends=None)

    assert result.with_dividends is None
    assert result.dividend_effect_xirr_pp is None
    assert result.dividend_effect_twr_pp is None


def test_d1_the_dividend_effect_is_with_minus_without() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [point(date(2023, 1, 1), "1000", "1000")]
    dividends = [DividendFlow(date(2022, 1, 1), ISIN, d("100"))]

    result = run(points, flows, dividends)

    assert result.with_dividends is not None
    assert near(result.without_dividends.xirr_pct, d(0), "1e-6")
    assert result.dividend_effect_xirr_pp is not None and result.dividend_effect_xirr_pp > 0
    assert result.dividend_effect_twr_pp is not None and result.dividend_effect_twr_pp > 0


def test_u1_an_uncovered_sell_blanks_the_depot_xirr() -> None:
    flows = [flow(date(2021, 1, 1), "-1000")]
    points = [point(date(2023, 1, 1), "1210", "1000")]
    uncovered = [Uncovered(event_id="s1", isin=ISIN, missing_qty=d("1"))]

    result = run(points, flows, uncovered=uncovered)

    assert result.without_dividends.xirr_pct is None
    assert result.without_dividends.twr_pct is not None


def test_no_flows_or_no_points_gives_nothing() -> None:
    assert performance([], [flow(date(2021, 1, 1), "-1")], None, [], [], [], 0, 0) is None
    assert performance([point(date(2021, 2, 1), "1")], [], None, [], [], [], 0, 0) is None
    # Every point is before the first flow.
    assert (
        performance(
            [point(date(2020, 1, 1), "1")], [flow(date(2021, 1, 1), "-1")], None, [], [], [], 0, 0
        )
        is None
    )


def test_a_period_that_loses_more_than_everything_has_no_twr() -> None:
    # Two periods of -180 % and -225 % would multiply to a flat return: (-0.8) * (-1.25) = 1.
    points = [
        point(date(2021, 1, 1), "1000"),
        point(date(2022, 1, 1), "200"),
        point(date(2023, 1, 1), "200"),
    ]
    flows = [
        flow(date(2020, 7, 1), "-1000"),  # the first period ends flat: R = 0
        flow(date(2022, 1, 1), "-1000"),  # R = (200 - 1000 - 1000) / 1000 = -1.8
        flow(date(2023, 1, 1), "-450"),  # R = (200 - 200 - 450) / 200 = -2.25
    ]

    result = performance(points, flows, None, [], [], [], 0, 0)

    assert result is not None
    assert result.without_dividends.twr_pct is None
    assert result.without_dividends.twr_pa_pct is None


def index_inputs() -> tuple[list[ValuePoint], list[CashFlow]]:
    points = [
        point(date(2021, 1, 1), "1000"),  # flat
        point(date(2022, 1, 1), "1100"),  # +10 %
        point(date(2023, 1, 1), "990"),  # -10 %
    ]
    return points, [flow(date(2020, 7, 1), "-1000")]


def test_the_twr_index_links_the_periods_from_100() -> None:
    points, flows = index_inputs()
    dividends = [DividendFlow(date(2021, 6, 1), ISIN, d("50"))]  # +15 % that year

    result = performance(points, flows, dividends, [], [], [], 0, 0)

    assert result is not None
    assert [item.date for item in result.twr_index] == [
        date(2020, 6, 30),
        date(2021, 1, 1),
        date(2022, 1, 1),
        date(2023, 1, 1),
    ]
    assert [item.without_dividends for item in result.twr_index] == [100, 100, 110, 99]
    assert [item.with_dividends for item in result.twr_index] == [100, 100, 115, d("103.5")]
    assert result.without_dividends.twr_pct == -1


def test_the_twr_index_stops_at_a_period_without_a_return() -> None:
    points, flows = index_inputs()
    points[1] = point(date(2022, 1, 1), "1100", cost=None)

    result = performance(points, flows, None, [], [], [], 0, 0)

    assert result is not None
    assert [item.without_dividends for item in result.twr_index] == [100, 100, None, None]
    assert [item.with_dividends for item in result.twr_index] == [None] * 4


def test_a_period_with_nothing_held_does_not_break_the_return() -> None:
    # Sold out in January 2021: a whole year of nothing follows.
    points = [
        point(date(2021, 1, 1), "110"),
        point(date(2022, 1, 1), "0"),
        point(date(2023, 1, 1), "0"),
    ]
    flows = [flow(date(2020, 7, 1), "-100"), flow(date(2021, 1, 2), "110")]

    result = performance(points, flows, None, [], [], [], 0, 0)

    assert result is not None
    # +10 on the buy's day-weighted base of 100 x 184/185; nothing happens after that.
    assert close(result.without_dividends.twr_pct, 100 * 10 / (100 * 184 / 185))
