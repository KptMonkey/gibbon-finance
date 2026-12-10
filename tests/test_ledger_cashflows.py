from datetime import date, time
from decimal import Decimal

from builders import ISIN, make_buy

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.ledger.adjustments import Adjustment
from gibbon_finance.ledger.cashflows import cash_flows


def sell(
    event_id: str,
    isin: str,
    qty: str,
    gross: str,
    date_: date,
    fee: str = "0",
    kapst: str = "0",
    soli: str = "0",
) -> Event:
    fee_d, kapst_d, soli_d = Decimal(fee), Decimal(kapst), Decimal(soli)
    gross_d = Decimal(gross)
    net = gross_d - fee_d - kapst_d - soli_d
    return Event(
        event_id=event_id,
        type=EventType.SELL,
        date=date_,
        isin=isin,
        name=f"{isin} Name",
        qty=Decimal(qty),
        price=gross_d / Decimal(qty),
        gross_amount=gross_d,
        fee=fee_d,
        kapst=kapst_d,
        soli=soli_d,
        net_amount=net,
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )


def test_case_a_cash_flows() -> None:
    events = [
        make_buy("b1", ISIN, "10", "1005.00", date(2024, 1, 10), fee="5.00"),
        make_buy("b2", ISIN, "5", "555.00", date(2024, 2, 10), fee="5.00"),
        sell("s1", ISIN, "12", "1440.00", date(2024, 3, 10), fee="5.00"),
    ]
    flows = cash_flows(events, [])
    assert [f.amount for f in flows] == [
        Decimal("-1005.00"),
        Decimal("-555.00"),
        Decimal("1435.00"),
    ]


def test_sell_with_tax_is_before_tax() -> None:
    events = [
        sell("s1", ISIN, "1", "100.00", date(2024, 1, 1), fee="1.00", kapst="10.00", soli="0.55"),
    ]
    (event,) = events
    assert event.net_amount == Decimal("88.45")
    (flow,) = cash_flows(events, [])
    assert flow.amount == Decimal("99.00")


def test_opening_lot_cash_flow() -> None:
    adjustments = [
        Adjustment(
            kind="opening_lot",
            date=date(2019, 5, 1),
            isin=ISIN,
            qty=Decimal("5"),
            cost=Decimal("250.00"),
            note="predates the Kauf PDFs",
        )
    ]
    events = [sell("s1", ISIN, "5", "300.00", date(2019, 6, 1))]
    flows = cash_flows(events, adjustments)
    assert flows[0].date == date(2019, 5, 1)
    assert flows[0].amount == Decimal("-250.00")


def test_split_adds_no_cash_flow() -> None:
    adjustments = [
        Adjustment(
            kind="split",
            date=date(2020, 8, 31),
            isin=ISIN,
            ratio=Decimal("4"),
            note="4:1 split",
        )
    ]
    flows = cash_flows([], adjustments)
    assert flows == []


def test_trades_of_one_day_follow_their_execution_time() -> None:
    # The ledger sells in the morning before it buys in the afternoon; the cash flows must too.
    day = date(2024, 3, 1)
    afternoon_buy = make_buy("a", ISIN, "1", "100", day).model_copy(update={"time": time(15, 0)})
    morning_sell = sell("b", ISIN, "1", "100", day).model_copy(update={"time": time(9, 0)})

    result = cash_flows([afternoon_buy, morning_sell], [])

    assert [item.source_id for item in result] == ["b", "a"]
