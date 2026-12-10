import math
from datetime import date
from decimal import Decimal

from gibbon_finance.analytics.benchmark import (
    Simulation,
    Unavailable,
    compare,
    price_on_or_before,
    simulate,
)
from gibbon_finance.analytics.market import DividendFlow
from gibbon_finance.analytics.performance import Performance, Returns
from gibbon_finance.analytics.portfolio import ValuePoint
from gibbon_finance.ledger.cashflows import CashFlow
from gibbon_finance.market.benchmarks import Benchmark
from gibbon_finance.market.cache import DividendPoint, PricePoint

D = Decimal


def flow(day: date, amount: str) -> CashFlow:
    return CashFlow(date=day, isin="XX0000000000", source_id="test", amount=D(amount))


def price(day: date, close: str, currency: str = "EUR") -> PricePoint:
    return PricePoint(date=day, close=D(close), currency=currency)


def dividend(day: date, amount: str, currency: str = "EUR") -> DividendPoint:
    return DividendPoint(ex_date=day, amount=D(amount), currency=currency)


def simulated(result: Simulation | Unavailable) -> Simulation:
    assert isinstance(result, Simulation)
    return result


def test_price_on_or_before() -> None:
    prices = [price(date(2021, 1, 4), "10"), price(date(2021, 1, 6), "12")]

    assert price_on_or_before(prices, date(2021, 1, 3)) is None
    assert price_on_or_before(prices, date(2021, 1, 4)) == prices[0]
    assert price_on_or_before(prices, date(2021, 1, 5)) == prices[0]
    assert price_on_or_before(prices, date(2021, 1, 9)) == prices[1]


def test_b1_a_buy_buys_units_at_the_close() -> None:
    prices = [price(date(2021, 1, 1), "10"), price(date(2022, 1, 1), "11")]

    result = simulated(simulate([flow(date(2021, 1, 1), "-1000")], prices, None, date(2022, 1, 1)))

    units = result.units_on(date(2022, 1, 1))
    assert units == D(100)
    assert units * D("11") == D(1100)
    assert result.flows == [(date(2021, 1, 1), D(-1000))]
    assert result.clamped_sells == 0


def test_b2_two_buys_add_units() -> None:
    prices = [
        price(date(2021, 1, 1), "10"),
        price(date(2022, 1, 1), "20"),
        price(date(2023, 1, 1), "22"),
    ]
    flows = [flow(date(2021, 1, 1), "-1000"), flow(date(2022, 1, 1), "-1000")]

    result = simulated(simulate(flows, prices, None, date(2023, 1, 1)))

    assert result.units_by_day == [(date(2021, 1, 1), D(100)), (date(2022, 1, 1), D(150))]
    assert result.units_on(date(2021, 6, 1)) == D(100)
    assert result.units_on(date(2020, 12, 31)) == D(0)
    assert result.units_on(date(2023, 1, 1)) * D("22") == D(3300)


def test_a_sell_sells_units_worth_the_same_amount() -> None:
    prices = [price(date(2021, 1, 1), "10"), price(date(2022, 1, 1), "20")]
    flows = [flow(date(2021, 1, 1), "-1000"), flow(date(2022, 1, 1), "500")]

    result = simulated(simulate(flows, prices, None, date(2022, 1, 1)))

    assert result.units_on(date(2022, 1, 1)) == D(75)
    assert result.flows == [(date(2021, 1, 1), D(-1000)), (date(2022, 1, 1), D(500))]
    assert result.clamped_sells == 0


def test_b3_a_sell_larger_than_the_holding_is_clamped() -> None:
    prices = [price(date(2021, 1, 1), "10"), price(date(2022, 1, 1), "10")]
    flows = [flow(date(2021, 1, 1), "-1000"), flow(date(2022, 1, 1), "2000")]

    result = simulated(simulate(flows, prices, None, date(2022, 1, 1)))

    assert result.units_on(date(2022, 1, 1)) == D(0)
    assert result.flows == [(date(2021, 1, 1), D(-1000)), (date(2022, 1, 1), D(1000))]
    assert result.clamped_sells == 1
    assert result.withdrawal_shortfall == D(1000)


def test_a_sell_with_nothing_held_is_clamped_to_nothing() -> None:
    prices = [price(date(2021, 1, 1), "10")]

    result = simulated(simulate([flow(date(2021, 1, 1), "500")], prices, None, date(2021, 1, 1)))

    assert result.units_on(date(2021, 1, 1)) == D(0)
    assert result.flows == [(date(2021, 1, 1), D(0))]
    assert result.clamped_sells == 1
    assert result.withdrawal_shortfall == D(500)


def test_flows_after_as_of_are_ignored() -> None:
    days = [date(2021, 1, 1), date(2021, 6, 1), date(2022, 1, 1)]
    prices = [price(day, "10") for day in days]
    flows = [flow(date(2021, 1, 1), "-1000"), flow(date(2022, 1, 1), "-1000")]

    result = simulated(simulate(flows, prices, None, date(2021, 6, 1)))

    assert result.units_by_day == [(date(2021, 1, 1), D(100))]


def test_b4_dividends_are_paid_on_the_units_held_before_the_ex_date() -> None:
    ex_date = date(2021, 7, 1)
    prices = [price(date(2021, 1, 1), "10"), price(date(2021, 7, 1), "10")]
    flows = [flow(date(2021, 1, 1), "-1000"), flow(ex_date, "-1000")]

    result = simulated(simulate(flows, prices, [dividend(ex_date, "0.5")], ex_date))

    # 100 units before the ex-date; the buy on the ex-date itself gets nothing.
    assert result.dividend_flows == [(ex_date, D(50))]
    assert result.units_on(ex_date) == D(200)


def test_a_sell_on_the_ex_date_still_receives_the_dividend() -> None:
    ex_date = date(2021, 7, 1)
    prices = [price(date(2021, 1, 1), "10"), price(ex_date, "10")]
    flows = [flow(date(2021, 1, 1), "-1000"), flow(ex_date, "1000")]

    result = simulated(simulate(flows, prices, [dividend(ex_date, "0.5")], ex_date))

    assert result.dividend_flows == [(ex_date, D(50))]
    assert result.units_on(ex_date) == D(0)


def test_dividends_before_the_first_flow_or_after_as_of_are_left_out() -> None:
    prices = [price(date(2021, 1, 1), "10"), price(date(2021, 12, 31), "10")]
    dividends = [
        dividend(date(2020, 6, 1), "1"),
        dividend(date(2021, 1, 1), "1"),
        dividend(date(2021, 6, 1), "1"),
        dividend(date(2022, 1, 1), "1"),
    ]

    result = simulated(
        simulate([flow(date(2021, 1, 1), "-1000")], prices, dividends, date(2021, 12, 31))
    )

    assert result.dividend_flows == [(date(2021, 6, 1), D(100))]


def test_no_dividend_data_or_another_currency_gives_none_and_empty_means_none_paid() -> None:
    prices = [price(date(2021, 1, 1), "10")]
    flows = [flow(date(2021, 1, 1), "-1000")]
    as_of = date(2021, 1, 1)

    assert simulated(simulate(flows, prices, None, as_of)).dividend_flows is None
    usd = [dividend(date(2021, 1, 1), "1", "USD")]
    assert simulated(simulate(flows, prices, usd, as_of)).dividend_flows is None
    assert simulated(simulate(flows, prices, [], as_of)).dividend_flows == []


def test_b5_a_flow_on_a_saturday_uses_fridays_close() -> None:
    prices = [price(date(2021, 1, 1), "10"), price(date(2021, 1, 4), "20")]

    result = simulated(simulate([flow(date(2021, 1, 2), "-1000")], prices, None, date(2021, 1, 4)))

    assert result.units_on(date(2021, 1, 2)) == D(100)


def test_b5_a_flow_shortly_before_the_first_price_uses_the_first_price() -> None:
    prices = [price(date(2021, 1, 4), "20")]

    result = simulated(simulate([flow(date(2021, 1, 1), "-1000")], prices, None, date(2021, 1, 4)))

    assert result.units_on(date(2021, 1, 1)) == D(50)
    # The first price 7 days after the flow is still within the window.
    result = simulated(
        simulate([flow(date(2020, 12, 28), "-1000")], prices, None, date(2021, 1, 4))
    )
    assert result.units_on(date(2020, 12, 28)) == D(50)


def test_b5_a_flow_too_long_before_the_first_price_is_starts_late() -> None:
    prices = [price(date(2021, 1, 4), "20")]

    result = simulate([flow(date(2020, 12, 27), "-1000")], prices, None, date(2021, 1, 4))

    assert result == Unavailable("starts_late")


def test_b6_a_price_in_another_currency_is_not_eur() -> None:
    prices = [price(date(2021, 1, 1), "10"), price(date(2021, 1, 4), "10", "USD")]

    result = simulate([flow(date(2021, 1, 1), "-1000")], prices, None, date(2021, 1, 4))

    assert result == Unavailable("not_eur")


def test_b6_no_prices() -> None:
    result = simulate([flow(date(2021, 1, 1), "-1000")], [], None, date(2021, 1, 4))

    assert result == Unavailable("no_prices")


def test_b6_prices_that_end_more_than_a_week_before_as_of_are_ends_early() -> None:
    prices = [price(date(2021, 1, 1), "10")]
    flows = [flow(date(2021, 1, 1), "-1000")]

    assert simulate(flows, prices, None, date(2021, 1, 9)) == Unavailable("ends_early")
    assert isinstance(simulate(flows, prices, None, date(2021, 1, 8)), Simulation)


START = date(2021, 1, 1)
MIDDLE = date(2022, 1, 1)
END = date(2023, 1, 1)
IDX = Benchmark(ticker="IDX.DE", label="Demo World ETF")
BIG = Benchmark(ticker="BIG.DE", label="Demo Big Stock")


def returns(xirr_pct: str | None) -> Returns:
    return Returns(
        xirr_pct=None if xirr_pct is None else D(xirr_pct),
        twr_pct=None,
        twr_pa_pct=None,
        per_year=[],
        per_position=[],
    )


def performance(
    as_of: date = END,
    start: date = START,
    without: str | None = "5",
    with_: str | None = "6",
    has_dividends: bool = True,
) -> Performance:
    return Performance(
        as_of=as_of,
        start=start,
        periods=1,
        longest_period_days=(as_of - start).days,
        with_dividends=returns(with_) if has_dividends else None,
        without_dividends=returns(without),
        dividend_effect_xirr_pp=None,
        dividend_effect_twr_pp=None,
        dividends_missing_isins=0,
        dividends_uncertain_count=0,
    )


def two_buys() -> list[CashFlow]:
    return [flow(START, "-1000"), flow(MIDDLE, "-1000")]


def idx_prices() -> list[PricePoint]:
    return [price(START, "10"), price(MIDDLE, "20"), price(END, "22")]


def points(*values: tuple[date, str]) -> list[ValuePoint]:
    return [ValuePoint(day, D(value), None) for day, value in values]


def test_c1_the_benchmark_xirr_solves_the_simulated_flows() -> None:
    result = compare(
        [IDX],
        {"IDX.DE": idx_prices()},
        {},
        performance(),
        points((MIDDLE, "2100"), (END, "2500")),
        two_buys(),
        None,
    )

    assert result is not None
    benchmark = result.benchmarks[0]
    assert benchmark.unavailable is None
    assert benchmark.final_value == D(3300)
    # 1000 x^2 + 1000 x - 3300 = 0 with x = 1 + r: both spans are 365 days.
    expected = ((-1 + math.sqrt(14.2)) / 2 - 1) * 100
    assert benchmark.without_dividends is not None
    assert benchmark.without_dividends.xirr_pct is not None
    assert abs(float(benchmark.without_dividends.xirr_pct) - expected) < 1e-7
    assert benchmark.without_dividends.total == D(3300)
    assert benchmark.without_dividends.mine_total == D(2500)
    assert benchmark.without_dividends.total_diff == D(-800)


def test_c2_under_a_year_there_is_no_xirr_but_still_values() -> None:
    as_of = date(2021, 6, 1)
    result = compare(
        [IDX],
        {"IDX.DE": [price(START, "10"), price(as_of, "12")]},
        {},
        performance(as_of=as_of, without=None, with_=None),
        points((as_of, "1100")),
        [flow(START, "-1000")],
        None,
    )

    assert result is not None
    variant = result.benchmarks[0].without_dividends
    assert variant is not None
    assert variant.xirr_pct is None
    assert variant.mine_xirr_pct is None
    assert variant.xirr_diff_pp is None
    assert variant.total == D(1200)
    assert variant.mine_total == D(1100)
    assert variant.total_diff == D(-100)


def test_c3_the_users_xirr_is_echoed_from_performance() -> None:
    result = compare(
        [IDX],
        {"IDX.DE": idx_prices()},
        {},
        performance(without="12.34"),
        points((END, "2500")),
        two_buys(),
        None,
    )

    assert result is not None
    variant = result.benchmarks[0].without_dividends
    assert variant is not None
    assert variant.mine_xirr_pct == D("12.34")
    assert variant.xirr_pct is not None
    assert variant.xirr_diff_pp == D("12.34") - variant.xirr_pct


def test_c4_the_with_variant_adds_the_dividends_to_both_sides() -> None:
    result = compare(
        [IDX],
        {"IDX.DE": idx_prices()},
        {"IDX.DE": [dividend(date(2022, 6, 1), "0.5")]},
        performance(),
        points((END, "2500")),
        two_buys(),
        [DividendFlow(date(2022, 6, 1), "XX0000000000", D(30))],
    )

    assert result is not None
    benchmark = result.benchmarks[0]
    with_, without = benchmark.with_dividends, benchmark.without_dividends
    assert with_ is not None and without is not None
    # 150 units before the ex-date, 0.5 each.
    assert with_.total == D(3375)
    assert with_.mine_total == D(2530)
    assert with_.total_diff == D(-845)
    assert with_.mine_xirr_pct == D(6)
    assert without.mine_xirr_pct == D(5)
    assert with_.xirr_pct != without.xirr_pct
    assert with_.xirr_pct is not None and without.xirr_pct is not None
    assert with_.xirr_pct > without.xirr_pct


def test_c4_no_dividend_data_gives_no_with_variant_and_an_empty_list_gives_equal_variants() -> None:
    args = ([IDX], {"IDX.DE": idx_prices()})
    rest = (performance(), points((END, "2500")), two_buys(), None)

    missing = compare(*args, {}, *rest)
    empty = compare(*args, {"IDX.DE": []}, *rest)

    assert missing is not None and empty is not None
    assert missing.benchmarks[0].with_dividends is None
    assert missing.benchmarks[0].without_dividends is not None
    with_, without = empty.benchmarks[0].with_dividends, empty.benchmarks[0].without_dividends
    assert with_ is not None and without is not None
    assert (with_.total, with_.xirr_pct) == (without.total, without.xirr_pct)


def test_c4_a_non_eur_dividend_list_removes_only_the_with_variant() -> None:
    result = compare(
        [IDX],
        {"IDX.DE": idx_prices()},
        {"IDX.DE": [dividend(date(2022, 6, 1), "0.5", currency="USD")]},
        performance(),
        points((END, "2500")),
        two_buys(),
        [],
    )

    assert result is not None
    benchmark = result.benchmarks[0]
    assert benchmark.unavailable is None
    assert benchmark.with_dividends is None
    assert benchmark.without_dividends is not None
    assert benchmark.without_dividends.total == D(3300)


def test_c4_a_user_without_dividend_data_has_no_figures_on_their_side_of_the_with_variant() -> None:
    result = compare(
        [IDX],
        {"IDX.DE": idx_prices()},
        {"IDX.DE": []},
        performance(has_dividends=False),
        points((END, "2500")),
        two_buys(),
        None,
    )

    assert result is not None
    variant = result.benchmarks[0].with_dividends
    assert variant is not None
    assert variant.mine_xirr_pct is None
    assert variant.mine_total is None
    assert variant.total_diff is None
    assert variant.total == D(3300)


def test_c5_an_unavailable_benchmark_stays_listed_without_numbers() -> None:
    late = [price(date(2021, 6, 1), "10"), price(END, "11")]

    result = compare(
        [IDX, BIG],
        {"IDX.DE": idx_prices(), "BIG.DE": late},
        {},
        performance(),
        points((END, "2500")),
        two_buys(),
        None,
    )

    assert result is not None
    first, second = result.benchmarks
    assert first.unavailable is None
    assert second.ticker == "BIG.DE"
    assert second.unavailable == "starts_late"
    assert second.final_value is None
    assert second.series == []
    assert second.with_dividends is None and second.without_dividends is None


def test_a_ticker_without_cached_prices_has_no_prices() -> None:
    result = compare([IDX], {}, {}, performance(), points((END, "2500")), two_buys(), None)

    assert result is not None
    assert result.benchmarks[0].unavailable == "no_prices"


def test_c6_the_series_has_one_entry_per_point_from_the_first_flow_to_as_of() -> None:
    result = compare(
        [IDX],
        {"IDX.DE": idx_prices()},
        {},
        performance(),
        points(
            (date(2020, 12, 31), "0"),
            (START, "1000"),
            (MIDDLE, "2100"),
            (END, "2500"),
            (date(2023, 6, 1), "9999"),
        ),
        two_buys(),
        None,
    )

    assert result is not None
    benchmark = result.benchmarks[0]
    assert [item.date for item in benchmark.series] == [START, MIDDLE, END]
    assert [item.date for item in result.mine_series] == [START, MIDDLE, END]
    assert [item.value for item in result.mine_series] == [D(1000), D(2100), D(2500)]
    assert [item.value for item in benchmark.series] == [D(1000), D(3000), D(3300)]
    assert result.mine_value == D(2500)
    assert (result.as_of, result.start) == (END, START)


def test_no_performance_or_no_benchmarks_gives_no_comparison() -> None:
    args = ({"IDX.DE": idx_prices()}, {})
    rest = (points((END, "2500")), two_buys(), None)

    assert compare([IDX], *args, None, *rest) is None
    assert compare([], *args, performance(), *rest) is None


def test_c7_withdrawals_the_benchmark_could_not_match_count_for_the_user() -> None:
    # 1000 in, 2000 out: the flat benchmark can pay out only 1000. Both end at 0, but the user
    # was paid 1000 more.
    result = compare(
        [IDX],
        {"IDX.DE": [price(START, "10"), price(END, "10")]},
        {},
        performance(),
        points((END, "0")),
        [flow(START, "-1000"), flow(END, "2000")],
        [],
    )

    assert result is not None
    benchmark = result.benchmarks[0]
    assert benchmark.clamped_sells == 1
    assert benchmark.withdrawal_shortfall == D(1000)
    assert benchmark.without_dividends is not None
    assert benchmark.without_dividends.total == D(0)
    assert benchmark.without_dividends.mine_total == D(0)
    assert benchmark.without_dividends.total_diff == D(1000)


def test_a_flow_inside_a_long_gap_in_the_prices_is_has_gap() -> None:
    prices = [price(date(2021, 1, 4), "10"), price(date(2021, 6, 1), "20")]

    result = simulate([flow(date(2021, 4, 1), "-100")], prices, None, date(2021, 6, 1))

    assert result == Unavailable("has_gap")


def test_a_valuation_date_inside_a_long_gap_in_the_prices_is_has_gap() -> None:
    prices = [price(date(2021, 1, 4), "10"), price(date(2022, 1, 4), "20")]
    day = date(2022, 1, 4)

    result = compare(
        [Benchmark(ticker="IDX", label="Index")],
        {"IDX": prices},
        {},
        performance(start=date(2021, 1, 4), as_of=day),
        points((date(2021, 6, 30), "100"), (day, "100")),
        [flow(date(2021, 1, 4), "-100")],
        None,
    )

    assert result is not None
    assert result.benchmarks[0].unavailable == "has_gap"


def test_a_valuation_before_the_first_price_is_starts_late() -> None:
    prices = [price(date(2021, 1, 8), "10")]

    result = simulate([flow(date(2021, 1, 4), "-100")], prices, None, date(2021, 1, 5))

    assert result == Unavailable("starts_late")
