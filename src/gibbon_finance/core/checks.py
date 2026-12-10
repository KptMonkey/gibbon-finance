from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from gibbon_finance.core.errors import ChecksumError
from gibbon_finance.core.event import Event, EventType


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    ok: bool
    expected: Decimal
    actual: Decimal
    formula: str


def trade_checks(event: Event) -> list[Check]:
    """Run the arithmetic checks for a buy or sell. Dividends have no checks yet."""
    if event.type == EventType.DIVIDEND:
        return []
    return [_net_check(event), _gross_check(event)]


def verify(event: Event) -> list[Check]:
    """Run the checks and raise ChecksumError if any fails."""
    checks = trade_checks(event)
    if not all(check.ok for check in checks):
        raise ChecksumError(checks)
    return checks


def _net_check(event: Event) -> Check:
    if event.type == EventType.SELL:
        expected = event.gross_amount - event.fee - event.kapst - event.soli
        formula = f"{event.gross_amount} − {event.kapst} − {event.soli} − {event.fee} = {expected}"
    else:
        expected = event.gross_amount + event.fee
        formula = f"{event.gross_amount} + {event.fee} = {expected}"
    return Check(
        name="net_amount",
        ok=event.net_amount == expected,
        expected=expected,
        actual=event.net_amount,
        formula=formula,
    )


def within_print_tolerance(qty: Decimal, price: Decimal, amount: Decimal) -> bool:
    """True if amount is within rounding distance of qty × price.

    The printed price is rounded, so qty × price is only approximate.
    Half a unit of the last printed digit, times qty, plus one cent.
    """
    expected = qty * price
    tolerance = qty * Decimal("0.5") * Decimal(10) ** price.as_tuple().exponent
    tolerance += Decimal("0.01")
    return abs(amount - expected) <= tolerance


def _gross_check(event: Event) -> Check:
    expected = event.qty * event.price
    return Check(
        name="gross_amount",
        ok=within_print_tolerance(event.qty, event.price, event.gross_amount),
        expected=expected,
        actual=event.gross_amount,
        formula=f"{event.qty} × {event.price} = {expected}",
    )
