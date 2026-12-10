from datetime import date
from decimal import Decimal

import pytest

from gibbon_finance.analytics.market import MarketHolding
from gibbon_finance.analytics.strategy import (
    StrategyStatus,
    buy_plan,
    cash_needed,
    sell_plan,
    status,
)
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.ledger.fifo import Ledger, build_ledger
from gibbon_finance.strategies.config import Member, Strategy

D = Decimal
A = "XX0DEMOAAAA1"
B = "XX0DEMOBBBB2"
C = "XX0DEMOCCCC3"


def holding(isin: str, value: str | None, qty: str = "1", cost: str | None = "1") -> MarketHolding:
    return MarketHolding(
        isin=isin,
        name=f"Fund {isin[-5]}",
        qty=D(qty),
        cost=None if cost is None else D(cost),
        market_value=None if value is None else D(value),
        value_source=None if value is None else "price",
        value_date=None if value is None else date(2025, 1, 3),
        statement_value=None,
        gain=None,
        gain_pct=None,
        weight_pct=None,
    )


def strategy(*targets: tuple[str, str], band: str = "5") -> Strategy:
    members = [Member(isin=isin, target_pct=D(pct)) for isin, pct in targets]
    return Strategy(id="s", name="S", band_pp=D(band), members=members)


def three() -> StrategyStatus:
    # 18,400 + 9,200 + 4,100 = 31,700
    return status(
        strategy((A, "50"), (B, "35"), (C, "15")),
        [holding(A, "18400"), holding(B, "9200"), holding(C, "4100")],
    )


def cents(value: Decimal | None) -> Decimal:
    assert value is not None
    return value.quantize(D("0.01"))


def amounts(plan_trades: list) -> list[tuple[str, Decimal]]:
    return [(trade.side, cents(trade.amount)) for trade in plan_trades]


def test_status_shows_each_share_against_its_target() -> None:
    result = three()

    assert result.total == D("31700")
    assert [cents(m.actual_pct) for m in result.members] == [D("58.04"), D("29.02"), D("12.93")]
    assert [cents(m.deviation_pp) for m in result.members] == [D("8.04"), D("-5.98"), D("-2.07")]
    assert [m.outside_band for m in result.members] == [True, True, False]
    assert result.needs_rebalancing is True
    assert result.unavailable is None


def test_cash_needed_for_the_band_and_for_the_exact_targets() -> None:
    to_band, exact = cash_needed(three())

    assert exact == D("5100")
    assert to_band == D("1754.55")  # 18,400 / 0.55 - 31,700, rounded up to the cent
    assert amounts(buy_plan(three(), exact).trades) == [
        ("hold", D("0.00")),
        ("buy", D("3680.00")),
        ("buy", D("1420.00")),
    ]


def test_the_band_amount_lands_inside_and_one_cent_less_does_not() -> None:
    to_band, _ = cash_needed(three())

    after = buy_plan(three(), to_band)
    short = buy_plan(three(), to_band - D("0.01"))

    assert all(abs(t.after_pct - w) <= 5 for t, w in zip(after.trades, [50, 35, 15], strict=True))
    assert abs(short.trades[0].after_pct - 50) > 5


def test_a_small_amount_is_split_over_the_gaps() -> None:
    plan = buy_plan(three(), D("100"))

    # 74.2307... and 25.7692...: the cent left over goes to the larger remainder.
    assert [t.amount for t in plan.trades] == [0, D("74.23"), D("25.77")]
    assert plan.cash_in == D("100")
    assert plan.cash_out == 0


def test_selling_and_buying_hits_the_targets() -> None:
    plan = sell_plan(three(), Ledger(positions={}, disposals=[], uncovered=[]))

    assert amounts(plan.trades) == [
        ("sell", D("2550.00")),
        ("buy", D("1895.00")),
        ("buy", D("655.00")),
    ]
    assert [t.after_pct for t in plan.trades] == [50, 35, 15]
    assert plan.cash_in == plan.cash_out == D("2550")
    assert plan.trades[0].realised_gain is None  # no lots to estimate from


def test_new_money_in_the_sell_mode_is_part_of_the_targets() -> None:
    plan = sell_plan(three(), Ledger(positions={}, disposals=[], uncovered=[]), D("300"))

    # 32,000 after: 16,000 / 11,200 / 4,800
    assert amounts(plan.trades) == [
        ("sell", D("2400.00")),
        ("buy", D("2000.00")),
        ("buy", D("700.00")),
    ]


def test_inside_the_band_nothing_is_needed() -> None:
    result = status(strategy((A, "70"), (B, "30")), [holding(A, "14800"), holding(B, "6300")])

    assert result.needs_rebalancing is False
    assert cash_needed(result)[0] == 0


def test_an_underweight_can_be_what_decides_the_band_amount() -> None:
    result = status(
        strategy((A, "40"), (B, "40"), (C, "20")),
        [holding(A, "4500"), holding(B, "4500"), holding(C, "1000")],
    )

    to_band, _ = cash_needed(result)

    # (1,000 + x) / (10,000 + x) >= 15 % gives x >= 500 / 0.85 = 588.2352...
    assert to_band == D("588.24")


def test_a_share_exactly_on_the_edge_is_inside() -> None:
    result = status(strategy((A, "50"), (B, "50")), [holding(A, "550"), holding(B, "450")])

    assert result.needs_rebalancing is False


def test_one_member_is_always_inside() -> None:
    result = status(strategy((A, "100")), [holding(A, "123.45")])

    assert result.needs_rebalancing is False
    assert cash_needed(result) == (0, 0)


def test_a_member_not_held_has_value_zero_and_takes_its_given_name() -> None:
    result = status(strategy((A, "50"), (B, "50")), [holding(A, "100")], {B: "Old fund"})

    assert result.members[1].value == 0
    assert result.members[1].name == "Old fund"
    assert result.needs_rebalancing is True
    assert cash_needed(result) == (D("81.82"), D("100"))  # 100 / 0.55 - 100


@pytest.mark.parametrize(
    ("rows", "code"),
    [([holding(A, "100"), holding(B, None)], "no_value"), ([], "empty")],
)
def test_unavailable_strategies_have_no_plan(rows: list[MarketHolding], code: str) -> None:
    result = status(strategy((A, "50"), (B, "50")), rows)

    assert result.unavailable == code
    assert result.needs_rebalancing is False
    assert all(m.actual_pct is None for m in result.members)
    with pytest.raises(ValueError, match=code):
        buy_plan(result, D("100"))


def test_rounded_trades_never_add_up_to_more_than_the_amount() -> None:
    isins = [A, B, C, "XX0DEMODDDD4"]
    current = status(
        strategy(*((isin, "25") for isin in isins)), [holding(isin, "100") for isin in isins]
    )

    # 0.005 each: rounding every trade on its own would spend 0.04.
    plan = buy_plan(current, D("0.02"))

    assert sorted(t.amount for t in plan.trades) == [0, 0, D("0.01"), D("0.01")]
    assert plan.cash_in == D("0.02")
    assert sum(t.after_pct for t in plan.trades) == pytest.approx(D("100"))


def test_buys_and_sells_differ_by_the_new_money_to_the_cent() -> None:
    current = status(
        strategy((A, "33.33"), (B, "33.33"), (C, "33.34")),
        [holding(A, "500.004"), holding(B, "300.004"), holding(C, "100.004")],
    )

    plan = sell_plan(current, Ledger(positions={}, disposals=[], uncovered=[]), D("0.01"))

    assert plan.cash_in - plan.cash_out == D("0.01")
    assert all(t.amount == t.amount.quantize(D("0.01")) for t in plan.trades)


def lot(event_id: str, day: date, qty: str, net: str) -> Event:
    return Event(
        event_id=event_id,
        type=EventType.BUY,
        date=day,
        isin=A,
        name="Fund A",
        qty=D(qty),
        price=D(net) / D(qty),
        gross_amount=D(net),
        fee=D("0"),
        net_amount=D(net),
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )


def test_the_gain_of_a_sale_uses_the_oldest_lots_first() -> None:
    ledger = build_ledger(
        [lot("1", date(2020, 1, 1), "2", "100"), lot("2", date(2021, 1, 1), "6", "480")], []
    )
    current = status(
        strategy((A, "50"), (B, "50")),
        [holding(A, "800", qty="8", cost="580"), holding(B, "200")],
    )

    plan = sell_plan(current, ledger)

    # Sell 300 = 3 units at 100: both of the first lot (100) and one of the second (80).
    assert plan.trades[0].amount == D("300")
    assert plan.trades[0].realised_gain == D("120")


def test_no_gain_estimate_without_a_trusted_cost() -> None:
    ledger = build_ledger([lot("1", date(2020, 1, 1), "8", "400")], [])
    current = status(
        strategy((A, "50"), (B, "50")),
        [holding(A, "800", qty="8", cost=None), holding(B, "200")],
    )

    assert sell_plan(current, ledger).trades[0].realised_gain is None
