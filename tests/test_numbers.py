from collections.abc import Callable
from datetime import date
from decimal import Decimal

import pytest

from gibbon_finance.core.errors import ParseError
from gibbon_finance.core.numbers import parse_de_date, parse_de_decimal


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.000,00", Decimal("1000.00")),
        ("45,005", Decimal("45.005")),
        ("2,00", Decimal("2.00")),
        ("-1,10", Decimal("-1.10")),
        ("70", Decimal("70")),
    ],
)
def test_parse_de_decimal_keeps_printed_precision(text: str, expected: Decimal) -> None:
    result = parse_de_decimal(text)
    assert result == expected
    assert str(result) == str(expected)


@pytest.mark.parametrize("text", ["1,000.00", "abc", ""])
def test_parse_de_decimal_rejects(text: str) -> None:
    with pytest.raises(ParseError):
        parse_de_decimal(text)


def test_parse_de_date() -> None:
    assert parse_de_date("22.05.2024") == date(2024, 5, 22)


@pytest.mark.parametrize("text", ["2024-05-22", "31.02.2021"])
def test_parse_de_date_rejects(text: str) -> None:
    with pytest.raises(ParseError):
        parse_de_date(text)


@pytest.mark.parametrize(
    ("parse", "text"),
    [
        (parse_de_decimal, "secret-1,23x"),
        (parse_de_date, "secret-22.05.2024"),
        (parse_de_date, "31.02.2021"),
    ],
)
def test_an_error_never_echoes_the_text(parse: Callable[[str], object], text: str) -> None:
    with pytest.raises(ParseError) as raised:
        parse(text)
    assert text not in str(raised.value)
