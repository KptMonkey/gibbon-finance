"""Small builders shared by the tests. Fixture data only."""

from datetime import date, time
from decimal import Decimal

from gibbon_finance.core.event import Event, EventType

ISIN = "USEXAMPLE049"


def d(value: str) -> Decimal:
    return Decimal(value)


def make_buy(
    event_id: str,
    isin: str,
    qty: str,
    net: str,
    date_: date,
    fee: str = "0",
    time_: time | None = None,
) -> Event:
    """A EUR buy. `net` is the amount paid, so the gross amount is `net - fee`."""
    fee_d = Decimal(fee)
    gross = Decimal(net) - fee_d
    return Event(
        event_id=event_id,
        type=EventType.BUY,
        date=date_,
        time=time_,
        isin=isin,
        name=f"{isin} Name",
        qty=Decimal(qty),
        price=gross / Decimal(qty),
        gross_amount=gross,
        fee=fee_d,
        net_amount=Decimal(net),
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )
