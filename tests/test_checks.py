from datetime import date
from decimal import Decimal

import pytest

from gibbon_finance.core.checks import trade_checks, verify, within_print_tolerance
from gibbon_finance.core.errors import ChecksumError
from gibbon_finance.core.event import Event, EventType


def make_event(
    *,
    event_type: EventType,
    qty: str,
    price: str,
    gross: str,
    net: str,
    fee: str = "0",
    kapst: str = "0",
    soli: str = "0",
) -> Event:
    return Event(
        event_id="test:1.001",
        type=event_type,
        date=date(2024, 5, 22),
        isin="USEXAMPLE049",
        name="Test Inc.",
        qty=Decimal(qty),
        price=Decimal(price),
        gross_amount=Decimal(gross),
        fee=Decimal(fee),
        kapst=Decimal(kapst),
        soli=Decimal(soli),
        net_amount=Decimal(net),
        currency="EUR",
        source_module="test",
        source_file="test.pdf",
    )


def kapst_sell(net: str = "541.25") -> Event:
    return make_event(
        event_type=EventType.SELL,
        qty="3.00",
        price="200.00",
        gross="600.00",
        fee="6.00",
        kapst="50.00",
        soli="2.75",
        net=net,
    )


def quellensteuer_sell() -> Event:
    return make_event(
        event_type=EventType.SELL,
        qty="20.00",
        price="45.005",
        gross="900.10",
        fee="7.00",
        kapst="18.00",
        soli="0.99",
        net="874.11",
    )


def whole_buy(gross: str = "330.00", net: str = "335.90") -> Event:
    return make_event(
        event_type=EventType.BUY,
        qty="4.00",
        price="82.50",
        gross=gross,
        fee="5.90",
        net=net,
    )


def sparplan_buy() -> Event:
    return make_event(
        event_type=EventType.BUY,
        qty="1.28558",
        price="54.45",
        gross="70.00",
        net="70.00",
    )


@pytest.mark.parametrize("event", [kapst_sell(), quellensteuer_sell(), whole_buy(), sparplan_buy()])
def test_real_trades_pass(event: Event) -> None:
    checks = verify(event)
    assert checks
    assert all(check.ok for check in checks)


def test_sparplan_gross_passes_despite_rounding() -> None:
    gross_check = next(c for c in trade_checks(sparplan_buy()) if c.name == "gross_amount")
    assert gross_check.ok
    assert gross_check.expected == Decimal("1.28558") * Decimal("54.45")


def test_wrong_net_fails_net_check() -> None:
    with pytest.raises(ChecksumError) as exc_info:
        verify(kapst_sell(net="541.35"))
    failed = [check for check in exc_info.value.checks if not check.ok]
    assert [check.name for check in failed] == ["net_amount"]
    assert failed[0].expected == Decimal("541.25")
    assert failed[0].actual == Decimal("541.35")


def test_buy_gross_off_by_one_fails_gross_check() -> None:
    # Net is kept consistent with the wrong gross, so only the gross check fails.
    with pytest.raises(ChecksumError) as exc_info:
        verify(whole_buy(gross="331.00", net="336.90"))
    failed = [check for check in exc_info.value.checks if not check.ok]
    assert [check.name for check in failed] == ["gross_amount"]


def test_net_amount_serialises_as_string() -> None:
    assert kapst_sell().model_dump(mode="json")["net_amount"] == "541.25"


def test_within_print_tolerance() -> None:
    qty, price = Decimal("1.28558"), Decimal("54.45")
    assert within_print_tolerance(qty, price, Decimal("70.00"))
    assert not within_print_tolerance(qty, price, Decimal("70.10"))


def test_dividend_has_no_checks() -> None:
    dividend = make_event(
        event_type=EventType.DIVIDEND,
        qty="1",
        price="1",
        gross="1",
        net="1",
    )
    assert trade_checks(dividend) == []
