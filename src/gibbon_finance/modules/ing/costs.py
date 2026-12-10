import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from gibbon_finance.core.errors import ParseError
from gibbon_finance.modules.ing.fields import NUM, amount

# Cost-block lines. Matched with fullmatch: any other line in the block is an error.
FEE = re.compile(rf"Provision\s+([A-Z]{{3}})\s+({NUM})")
COURTAGE = re.compile(rf"Courtage\s+([A-Z]{{3}})\s+({NUM})")
VENUE_FEE = re.compile(rf"Handelsplatzgebühr\s+([A-Z]{{3}})\s+({NUM})")
KAPST = re.compile(rf"Kapitalertragsteuer\s+[\d,]+\s*%\s+([A-Z]{{3}})\s+({NUM})")
SOLI = re.compile(rf"Solidaritätszuschlag\s+[\d,]+\s*%\s+([A-Z]{{3}})\s+({NUM})")
SUBTOTAL = re.compile(rf"Zwischensumme\s+([A-Z]{{3}})\s+({NUM})")

Direction = Literal["debit", "credit"]


@dataclass(frozen=True)
class Costs:
    fee: Decimal
    kapst: Decimal
    soli: Decimal
    subtotal: Decimal | None


def parse_cost_block(lines: list[str], currency: str) -> Costs:
    """Parse the lines between Kurswert and Endbetrag. Every non-empty line must be known."""
    fee = kapst = soli = Decimal("0")
    subtotal: Decimal | None = None
    for line in lines:
        if not line:
            continue
        if match := FEE.fullmatch(line):
            fee += amount(match, currency, "Provision")
        elif match := COURTAGE.fullmatch(line):
            fee += amount(match, currency, "Courtage")
        elif match := VENUE_FEE.fullmatch(line):
            fee += amount(match, currency, "Handelsplatzgebühr")
        elif match := KAPST.fullmatch(line):
            kapst = amount(match, currency, "Kapitalertragsteuer")
        elif match := SOLI.fullmatch(line):
            soli = amount(match, currency, "Solidaritätszuschlag")
        elif match := SUBTOTAL.fullmatch(line):
            subtotal = amount(match, currency, "Zwischensumme")
        else:
            raise ParseError("Unknown line in cost block")
    return Costs(fee=fee, kapst=kapst, soli=soli, subtotal=subtotal)


def verify_subtotal(gross: Decimal, costs: Costs, *, direction: Direction) -> None:
    """A Zwischensumme line, if present, must equal the running subtotal."""
    if costs.subtotal is None:
        return
    if direction == "debit":
        expected = gross + costs.fee
    else:
        expected = gross - costs.fee - costs.kapst - costs.soli
    if costs.subtotal != expected:
        raise ParseError("Zwischensumme does not match the subtotal")
