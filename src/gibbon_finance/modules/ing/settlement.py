"""The steps a buy and a sell settlement share. Each document type brings its direction and, for a
sell, its realised gain."""

import re
from collections.abc import Callable
from decimal import Decimal
from typing import Literal

from pydantic import ValidationError

from gibbon_finance.core.checks import verify
from gibbon_finance.core.errors import ParseError, invalid_fields
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.numbers import parse_de_decimal
from gibbon_finance.modules.ing.costs import parse_cost_block, verify_subtotal
from gibbon_finance.modules.ing.fields import (
    NUM,
    amount,
    first_match,
    parse_trade_header,
    require_eur,
)

# Each pattern is matched against one stripped line, so the labels anchor the values.
GROSS = re.compile(rf"Kurswert\s+([A-Z]{{3}})\s+({NUM})")
# The side of the net line: a buy is paid (debit), a sell is received (credit).
NET_LABEL = {"debit": "Endbetrag zu Ihren Lasten", "credit": "Endbetrag zu Ihren Gunsten"}


def _no_gain(lines: list[str]) -> Decimal | None:
    return None


def parse_settlement(
    text: str,
    source_file: str,
    kind: EventType,
    direction: Literal["debit", "credit"],
    realized_gain: Callable[[list[str]], Decimal | None] = _no_gain,
) -> Event:
    """Parse one buy or sell settlement. Raises ParseError or ChecksumError; never guesses."""
    lines = [line.strip() for line in text.splitlines()]
    label = NET_LABEL[direction]
    wrong = NET_LABEL["credit" if direction == "debit" else "debit"]
    if any(line.startswith(wrong) for line in lines):
        document = "Buy" if kind == EventType.BUY else "Sell"
        raise ParseError(f"{document} document shows '{wrong}'")

    header = parse_trade_header(lines)

    gross_index, gross_match = first_match(lines, GROSS, "Kurswert")
    net_pattern = re.compile(rf"{label}\s+([A-Z]{{3}})\s+({NUM})")
    net_index, net_match = first_match(lines, net_pattern, label, start=gross_index + 1)
    currency = gross_match.group(1)
    require_eur(currency)
    gross = parse_de_decimal(gross_match.group(2))
    net = amount(net_match, currency, "Endbetrag")
    price = amount(header.price_match, currency, "Kurs")
    costs = parse_cost_block(lines[gross_index + 1 : net_index], currency)
    verify_subtotal(gross, costs, direction=direction)
    realized = realized_gain(lines)

    try:
        event = Event(
            event_id=f"ing:{header.order}",
            type=kind,
            date=header.trade_date,
            time=header.trade_time,
            isin=header.isin,
            name=header.name,
            qty=header.qty,
            price=price,
            gross_amount=gross,
            fee=costs.fee,
            kapst=costs.kapst,
            soli=costs.soli,
            net_amount=net,
            currency=currency,
            venue=header.venue,
            realized_gain_ing=realized,
            source_module="ing",
            source_file=source_file,
        )
    except ValidationError as exc:
        raise ParseError(f"Invalid values for: {invalid_fields(exc)}") from None

    verify(event)
    return event
