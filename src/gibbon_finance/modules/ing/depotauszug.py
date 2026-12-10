import re
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from gibbon_finance.core.checks import Check, within_print_tolerance
from gibbon_finance.core.errors import ChecksumError, ParseError, invalid_fields
from gibbon_finance.core.numbers import parse_de_date, parse_de_decimal
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.modules.ing.fields import NUM

# The statement date. Periodic statements print it on their own line; the year-end statement
# only has it embedded, with no spaces, inside a sentence in the intro paragraph.
DATE_PERIODIC = re.compile(r"Depotauszug per (\d{2}\.\d{2}\.\d{4})")
DATE_ANNUAL = re.compile(r"zum(\d{2}\.\d{2}\.\d{4})abgeschlossene")

TABLE_HEADER = re.compile(r"Stücke/Nominale Wertpapier-Informationen Kurs Kurswert")
# Kurswert (market value) is always EUR; Kurs (price) is usually EUR too, but a handful of
# foreign stocks print it in their native currency, with the FX rate spilling onto the
# continuation line (a pdfplumber column-layout artifact we do not try to undo).
POSITION = re.compile(rf"({NUM}) Stück (.+) ({NUM}) ([A-Z]{{3}}) ({NUM}) EUR")
ISIN_LINE = re.compile(r"ISIN \(WKN\): ([A-Z]{2}[A-Z0-9]{9}\d) \([A-Z0-9]+\)")
VERWAHRART_LINE = re.compile(r"Verwahrart: .+")
LAGERLAND_LINE = re.compile(r"Lagerland: .+")
SUBTOTAL_LINE = re.compile(rf"Übertrag Kurswert {NUM} EUR")
TOTAL_LINE = re.compile(rf"Anzahl Posten: (\d+) Gesamtkurswert ({NUM}) EUR")


def parse_depotauszug(text: str, source_file: str) -> Statement:
    """Parse one ING Depotauszug (depot statement). Raises ParseError or ChecksumError."""
    statement_date = _statement_date(text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    positions: list[StatementPosition] = []
    checks: list[Check] = []
    total: tuple[Decimal, int] | None = None  # (Gesamtkurswert, Anzahl Posten)
    index = 0
    while index < len(lines):
        if not TABLE_HEADER.fullmatch(lines[index]):
            index += 1
            continue
        index += 1
        if index >= len(lines) or lines[index] != "Devisenkurs":
            raise ParseError("Expected 'Devisenkurs' after the table header")
        index += 1
        index, total = _parse_table(lines, index, positions, checks, total)

    if not positions:
        raise ParseError("Depotauszug without positions")
    # The total line is what proves the statement is complete: a cut-off table never reaches it.
    if total is None:
        raise ParseError("Depotauszug without a final total line")
    total_value, position_count = total

    market_values = [p.market_value for p in positions if p.market_value is not None]
    checks.append(
        Check(
            name="total_market_value",
            ok=sum(market_values, Decimal("0")) == total_value,
            expected=total_value,
            actual=sum(market_values, Decimal("0")),
            formula="sum(market_value) = Gesamtkurswert",
        )
    )
    checks.append(
        Check(
            name="position_count",
            ok=len(positions) == position_count,
            expected=Decimal(position_count),
            actual=Decimal(len(positions)),
            formula="count(positions) = Anzahl Posten",
        )
    )
    if not all(check.ok for check in checks):
        raise ChecksumError(checks)

    try:
        return Statement(
            statement_id=f"ing:depot:{statement_date.isoformat()}",
            date=statement_date,
            positions=tuple(positions),
            source_module="ing",
            source_file=source_file,
        )
    except ValidationError as exc:
        raise ParseError(f"Invalid values for: {invalid_fields(exc)}") from None


def _statement_date(text: str) -> date:
    match = DATE_PERIODIC.search(text) or DATE_ANNUAL.search(text)
    if match is None:
        raise ParseError("Missing statement date")
    return parse_de_date(match.group(1))


def _parse_table(
    lines: list[str],
    index: int,
    positions: list[StatementPosition],
    checks: list[Check],
    total: tuple[Decimal, int] | None,
) -> tuple[int, tuple[Decimal, int] | None]:
    while True:
        if index >= len(lines):
            raise ParseError("Depotauszug table did not end with a total line")
        line = lines[index]

        if SUBTOTAL_LINE.fullmatch(line):
            return index + 1, total

        total_match = TOTAL_LINE.fullmatch(line)
        if total_match:
            count, value = int(total_match.group(1)), parse_de_decimal(total_match.group(2))
            return index + 1, (value, count)

        match = POSITION.fullmatch(line)
        if match is None:
            raise ParseError(f"Unexpected line in Depotauszug position table (line {index + 1})")
        index = _parse_position(lines, index, match, positions, checks)


def _parse_position(
    lines: list[str],
    index: int,
    match: re.Match[str],
    positions: list[StatementPosition],
    checks: list[Check],
) -> int:
    qty_str, name_start, price_str, price_currency, market_value_str = match.groups()
    if index + 1 >= len(lines):
        raise ParseError(f"Position missing its continuation line (line {index + 1})")
    name = f"{name_start} {lines[index + 1]}"

    isin_index = index + 2
    if isin_index >= len(lines):
        raise ParseError(f"Position missing its ISIN line (line {index + 1})")
    isin_match = ISIN_LINE.fullmatch(lines[isin_index])
    if isin_match is None:
        raise ParseError(f"Expected an ISIN line after the position (line {isin_index + 1})")

    qty = parse_de_decimal(qty_str)
    market_value = parse_de_decimal(market_value_str)
    # A price not in EUR cannot be checked against the EUR market value without FX math,
    # which is out of scope; keep the position (qty and market value are still real holdings
    # data) but leave price out rather than guess.
    price = parse_de_decimal(price_str) if price_currency == "EUR" else None
    if price is not None:
        checks.append(
            Check(
                name=f"market_value:position {len(positions) + 1}",
                ok=within_print_tolerance(qty, price, market_value),
                expected=qty * price,
                actual=market_value,
                formula=f"{qty} × {price} = {qty * price}",
            )
        )
    positions.append(
        StatementPosition(
            isin=isin_match.group(1),
            name=name,
            qty=qty,
            currency="EUR",
            price=price,
            market_value=market_value,
        )
    )

    next_index = isin_index + 1
    if next_index < len(lines) and VERWAHRART_LINE.fullmatch(lines[next_index]):
        next_index += 1
    if next_index < len(lines) and LAGERLAND_LINE.fullmatch(lines[next_index]):
        next_index += 1
    return next_index
