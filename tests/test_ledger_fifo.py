from datetime import date, time
from decimal import ROUND_HALF_UP, Decimal

import pytest
from builders import ISIN, make_buy

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.ledger.adjustments import Adjustment
from gibbon_finance.ledger.fifo import LedgerError, build_ledger

OLD_ISIN = "USEXAMPLE049"
NEW_ISIN = "USEXAMPLE916"


def sell(
    event_id: str,
    isin: str,
    qty: str,
    gross: str,
    date_: date,
    fee: str = "0",
    gain_ing: str | None = None,
    time_: time | None = None,
) -> Event:
    fee_d = Decimal(fee)
    gross_d = Decimal(gross)
    return Event(
        event_id=event_id,
        type=EventType.SELL,
        date=date_,
        time=time_,
        isin=isin,
        name=f"{isin} Name",
        qty=Decimal(qty),
        price=gross_d / Decimal(qty),
        gross_amount=gross_d,
        fee=fee_d,
        net_amount=gross_d - fee_d,
        currency="EUR",
        realized_gain_ing=Decimal(gain_ing) if gain_ing is not None else None,
        source_module="test",
        source_file="test.csv",
    )


def case_a_events() -> list[Event]:
    return [
        make_buy("b1", ISIN, "10", "1005.00", date(2024, 1, 10), fee="5.00"),
        make_buy("b2", ISIN, "5", "555.00", date(2024, 2, 10), fee="5.00"),
        sell("s1", ISIN, "12", "1440.00", date(2024, 3, 10), fee="5.00"),
    ]


def test_a_basic_fifo() -> None:
    ledger = build_ledger(case_a_events(), [])
    (disposal,) = ledger.disposals
    assert disposal.proceeds == Decimal("1435.00")
    assert disposal.cost == Decimal("1227.00")
    assert disposal.gain == Decimal("208.00")
    assert len(disposal.taken) == 2
    position = ledger.positions[ISIN]
    assert position.qty == Decimal("3")
    assert position.cost == Decimal("333.00")


def test_b_non_terminating_split() -> None:
    events = [
        make_buy("b1", ISIN, "3", "100.00", date(2024, 1, 1)),
        sell("s1", ISIN, "1", "40.00", date(2024, 1, 2)),
        sell("s2", ISIN, "2", "80.00", date(2024, 1, 3)),
    ]
    ledger = build_ledger(events, [])
    first, second = ledger.disposals
    assert first.gain.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == Decimal("6.67")
    assert second.gain.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == Decimal("13.33")
    assert first.cost + second.cost == Decimal("100.00")
    assert ledger.positions == {}


def test_c_split() -> None:
    events = [
        make_buy("b1", ISIN, "2", "600.00", date(2020, 1, 10)),
        sell("s1", ISIN, "8", "1000.00", date(2020, 9, 10)),
    ]
    adjustments = [
        Adjustment(
            kind="split",
            date=date(2020, 8, 31),
            isin=ISIN,
            ratio=Decimal("4"),
            note="4:1 split",
        )
    ]
    ledger = build_ledger(events, adjustments)
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("600.00")
    assert disposal.gain == Decimal("400.00")
    assert ledger.uncovered == []


def test_d_split_on_trade_day() -> None:
    events = [
        make_buy("b1", ISIN, "2", "600.00", date(2020, 1, 10)),
        sell("s1", ISIN, "8", "1000.00", date(2020, 8, 31)),
    ]
    adjustments = [
        Adjustment(
            kind="split",
            date=date(2020, 8, 31),
            isin=ISIN,
            ratio=Decimal("4"),
            note="4:1 split",
        )
    ]
    ledger = build_ledger(events, adjustments)
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("600.00")
    assert disposal.gain == Decimal("400.00")
    assert ledger.uncovered == []


def test_e_isin_change() -> None:
    events = [
        make_buy("b1", OLD_ISIN, "100", "200.00", date(2024, 1, 1)),
        sell("s1", NEW_ISIN, "10", "50.00", date(2024, 2, 1)),
    ]
    adjustments = [
        Adjustment(
            kind="isin_change",
            date=date(2024, 1, 15),
            isin=OLD_ISIN,
            new_isin=NEW_ISIN,
            ratio=Decimal("0.1"),
            note="corporate action",
        )
    ]
    ledger = build_ledger(events, adjustments)
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("200.00")
    assert disposal.gain == Decimal("-150.00")
    # The lot keeps the buy's date across the ISIN change.
    assert [t.date for t in disposal.taken] == [date(2024, 1, 1)]


def test_f_opening_lot() -> None:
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
    ledger = build_ledger(events, adjustments)
    (disposal,) = ledger.disposals
    assert disposal.gain == Decimal("50.00")
    (taken,) = disposal.taken
    assert taken.source_id == "adjustment:1"


def test_g_uncovered() -> None:
    events = [
        make_buy("b1", ISIN, "1", "100.00", date(2024, 1, 1)),
        sell("s1", ISIN, "2", "300.00", date(2024, 1, 2)),
    ]
    ledger = build_ledger(events, [])
    (uncovered,) = ledger.uncovered
    assert uncovered.missing_qty == Decimal("1")
    (disposal,) = ledger.disposals
    assert disposal.qty == Decimal("2")
    assert disposal.cost == Decimal("100.00")


def test_h_same_day_buy_before_sell() -> None:
    events = [
        make_buy("b1", ISIN, "5", "500.00", date(2024, 1, 1)),
        make_buy("b2", ISIN, "5", "600.00", date(2024, 2, 1)),
        sell("s1", ISIN, "5", "700.00", date(2024, 2, 1)),
    ]
    ledger = build_ledger(events, [])
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("500.00")
    position = ledger.positions[ISIN]
    assert position.qty == Decimal("5")
    assert position.cost == Decimal("600.00")


def test_i_as_of() -> None:
    ledger = build_ledger(case_a_events(), [], as_of=date(2024, 2, 28))
    assert ledger.disposals == []
    position = ledger.positions[ISIN]
    assert position.qty == Decimal("15")
    assert position.cost == Decimal("1560.00")


def test_j_fractional() -> None:
    events = [
        make_buy("b1", ISIN, "3.12500", "150.00", date(2024, 1, 1)),
        make_buy("b2", ISIN, "1.84000", "100.00", date(2024, 1, 2)),
        sell("s1", ISIN, "4.96500", "260.00", date(2024, 1, 3)),
    ]
    ledger = build_ledger(events, [])
    assert ledger.positions == {}
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("250.00")


def test_k_dividend_event_raises() -> None:
    dividend = Event(
        event_id="d1",
        type=EventType.DIVIDEND,
        date=date(2024, 1, 1),
        isin=ISIN,
        name="Dividend",
        qty=Decimal("1"),
        price=Decimal("1"),
        gross_amount=Decimal("1"),
        net_amount=Decimal("1"),
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )
    with pytest.raises(LedgerError, match="d1"):
        build_ledger([dividend], [])


def test_k_non_eur_event_raises() -> None:
    usd_buy = make_buy("b1", ISIN, "1", "100.00", date(2024, 1, 1))
    usd_buy = usd_buy.model_copy(update={"currency": "USD"})
    with pytest.raises(LedgerError, match="b1"):
        build_ledger([usd_buy], [])


def merger_adjustment(ratio: str | None = None) -> Adjustment:
    return Adjustment(
        kind="isin_change",
        date=date(2022, 1, 10),
        isin=OLD_ISIN,
        new_isin=NEW_ISIN,
        ratio=Decimal(ratio) if ratio is not None else None,
        note="merger",
    )


def test_l_isin_change_merge_keeps_acquisition_order() -> None:
    # The moved OLD lot (2020) is older than the NEW lot already held (2021), so it goes first.
    events = [
        make_buy("b_old", OLD_ISIN, "1", "100.00", date(2020, 1, 10)),
        make_buy("b_new", NEW_ISIN, "1", "200.00", date(2021, 1, 10)),
        sell("s1", NEW_ISIN, "1", "300.00", date(2022, 2, 10)),
    ]
    ledger = build_ledger(events, [merger_adjustment()])
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("100.00")
    assert ledger.positions[NEW_ISIN].cost == Decimal("200.00")


def test_m_isin_change_merge_with_ratio() -> None:
    events = [
        make_buy("b_old", OLD_ISIN, "1", "100.00", date(2020, 1, 10)),
        make_buy("b_new", NEW_ISIN, "1", "200.00", date(2021, 1, 10)),
        sell("s1", NEW_ISIN, "1", "300.00", date(2022, 2, 10)),
    ]
    ledger = build_ledger(events, [merger_adjustment(ratio="2")])
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("50.00")
    assert ledger.positions[NEW_ISIN].qty == Decimal("2")


def test_n_equal_date_destination_lot_consumed_first() -> None:
    events = [
        make_buy("b_old", OLD_ISIN, "1", "100.00", date(2020, 1, 10)),
        make_buy("b_new", NEW_ISIN, "1", "200.00", date(2020, 1, 10)),
        sell("s1", NEW_ISIN, "1", "300.00", date(2022, 2, 10)),
    ]
    ledger = build_ledger(events, [merger_adjustment()])
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("200.00")


def test_o_same_day_buys_consumed_in_time_order() -> None:
    events = [
        make_buy("b", ISIN, "1", "100.00", date(2024, 1, 1), time_=time(9, 0)),
        make_buy("a", ISIN, "1", "200.00", date(2024, 1, 1), time_=time(15, 0)),
        sell("s", ISIN, "1", "300.00", date(2024, 2, 1)),
    ]
    ledger = build_ledger(events, [])
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("100.00")


def test_p_same_day_sell_before_later_buy() -> None:
    events = [
        make_buy("b0", ISIN, "1", "100.00", date(2024, 1, 1)),
        sell("s", ISIN, "1", "300.00", date(2024, 2, 1), time_=time(9, 0)),
        make_buy("b1", ISIN, "1", "200.00", date(2024, 2, 1), time_=time(15, 0)),
    ]
    ledger = build_ledger(events, [])
    (disposal,) = ledger.disposals
    assert disposal.cost == Decimal("100.00")
    assert ledger.positions[ISIN].cost == Decimal("200.00")
