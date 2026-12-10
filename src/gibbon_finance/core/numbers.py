import re
from datetime import date
from decimal import Decimal

from gibbon_finance.core.errors import ParseError

# "1.000,00" or "45,005" or "70". The comma is the decimal separator, dots group thousands.
_DECIMAL_GROUPED = re.compile(r"-?\d{1,3}(\.\d{3})*(,\d+)?")
_DECIMAL_PLAIN = re.compile(r"-?\d+(,\d+)?")
_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")


def parse_de_decimal(s: str) -> Decimal:
    """Parse a German number. Keeps the printed precision: "2,00" -> Decimal("2.00")."""
    if not (_DECIMAL_GROUPED.fullmatch(s) or _DECIMAL_PLAIN.fullmatch(s)):
        raise ParseError("Not a German number")
    return Decimal(s.replace(".", "").replace(",", "."))


def parse_de_date(s: str) -> date:
    """Parse a German date, dd.mm.yyyy."""
    match = _DATE.fullmatch(s)
    if match is None:
        raise ParseError("Not a German date")
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise ParseError("Invalid date") from exc
