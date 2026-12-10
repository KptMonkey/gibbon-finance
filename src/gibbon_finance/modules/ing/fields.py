import re
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal

from gibbon_finance.core.errors import ParseError, UnsupportedDocumentError
from gibbon_finance.core.numbers import parse_de_date, parse_de_decimal

# A German amount, e.g. "1.000,00", "45,005", "70". parse_de_decimal is the strict check.
NUM = r"-?[\d.]+(?:,\d+)?"

# Each pattern is matched against one stripped line, so the labels anchor the values.
# Shared by the buy and sell parsers: both print these fields in the same place and form.
ORDER = re.compile(r"Ordernummer\s+(\d+\.\d+)")
ISIN = re.compile(r"ISIN \(WKN\)\s+([A-Z]{2}[A-Z0-9]{9}\d)")
NAME = re.compile(r"Wertpapierbezeichnung\s*(.*)")
QTY = re.compile(rf"Nominale\s+Stück\s+({NUM})")
PRICE = re.compile(rf"Kurs\s+([A-Z]{{3}})\s+({NUM})")
VENUE = re.compile(r"Handelsplatz\s+(.+)")
DATE = re.compile(r"Ausführungstag / -zeit\s+(\d{2}\.\d{2}\.\d{4}) um (\d{2}:\d{2}:\d{2}) Uhr")


@dataclass(frozen=True)
class TradeHeader:
    order: str
    isin: str
    name: str
    qty: Decimal
    # Kept as a match: its currency is checked against the Kurswert currency by the caller.
    price_match: re.Match[str]
    venue: str
    trade_date: date
    trade_time: time


def parse_trade_header(lines: list[str]) -> TradeHeader:
    """Parse the header fields that buy and sell documents share. Raises ParseError."""
    order = first_match(lines, ORDER, "Ordernummer")[1].group(1)
    isin = first_match(lines, ISIN, "ISIN (WKN)")[1].group(1)

    name_start, name_match = first_match(lines, NAME, "Wertpapierbezeichnung")
    name_end, qty_match = first_match(lines, QTY, "Nominale", start=name_start)
    name_parts = [name_match.group(1), *lines[name_start + 1 : name_end]]
    name = " ".join(part for part in name_parts if part)

    price_match = first_match(lines, PRICE, "Kurs")[1]
    venue = first_match(lines, VENUE, "Handelsplatz")[1].group(1)
    date_match = first_match(lines, DATE, "Ausführungstag / -zeit")[1]

    return TradeHeader(
        order=order,
        isin=isin,
        name=name,
        qty=parse_de_decimal(qty_match.group(1)),
        price_match=price_match,
        venue=venue,
        trade_date=parse_de_date(date_match.group(1)),
        trade_time=_parse_time(date_match.group(2)),
    )


def require_eur(currency: str) -> None:
    """The ledger holds EUR only. A foreign-currency trade is refused here, at the boundary."""
    if currency != "EUR":
        raise UnsupportedDocumentError("Foreign-currency trades are not supported")


def first_match(
    lines: list[str], pattern: re.Pattern[str], field: str, start: int = 0
) -> tuple[int, re.Match[str]]:
    for index in range(start, len(lines)):
        match = pattern.match(lines[index])
        if match:
            return index, match
    raise ParseError(f"Missing field: {field}")


def amount(match: re.Match[str], currency: str, label: str) -> Decimal:
    if match.group(1) != currency:
        raise ParseError(f"{label} is not in {currency}")
    return parse_de_decimal(match.group(2))


def _parse_time(s: str) -> time:
    try:
        return time.fromisoformat(s)
    except ValueError as exc:
        raise ParseError("Invalid time in Ausführungstag / -zeit") from exc
