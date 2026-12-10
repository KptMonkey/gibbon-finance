from datetime import date, time
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.core.errors import ChecksumError, ParseError, UnsupportedDocumentError
from gibbon_finance.core.event import EventType
from gibbon_finance.modules.ing import parse_text

FIXTURES = Path(__file__).parent / "fixtures" / "ing"


def read_fixture(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


EXPECTED = {
    "kauf_whole": {
        "event_id": "ing:100000001.001",
        "type": EventType.BUY,
        "date": date(2024, 3, 11),
        "time": time(10, 15, 30),
        "isin": "USEXAMPLE023",
        "name": "Example Games Inc Registered Shares DL -,01",
        "qty": Decimal("4.00"),
        "price": Decimal("82.50"),
        "gross_amount": Decimal("330.00"),
        "fee": Decimal("5.90"),
        "kapst": Decimal("0"),
        "soli": Decimal("0"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("335.90"),
        "currency": "EUR",
        "venue": "Direkthandel",
        "realized_gain_ing": None,
        "source_module": "ing",
    },
    "kauf_zwischensumme": {
        "event_id": "ing:100000002.001",
        "type": EventType.BUY,
        "date": date(2024, 6, 19),
        "isin": "ATEXAMPLE031",
        "name": "Example Bond Fund One Inhaber-Anteile R o.N.",
        "qty": Decimal("35.00"),
        "price": Decimal("91.113"),
        "gross_amount": Decimal("3188.96"),
        "fee": Decimal("0"),
        "kapst": Decimal("0"),
        "soli": Decimal("0"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("3188.96"),
        "currency": "EUR",
        "venue": "Direkthandel",
        "realized_gain_ing": None,
        "source_module": "ing",
    },
    "kauf_sparplan_fractional": {
        "event_id": "ing:100000003.001",
        "type": EventType.BUY,
        "date": date(2024, 3, 4),
        "isin": "DEEXAMPLE011",
        "name": "Example Europe 600 ETF DE Inhaber-Anteile",
        "qty": Decimal("3.12500"),
        "price": Decimal("48.00"),
        "gross_amount": Decimal("150.00"),
        "fee": Decimal("0"),
        "kapst": Decimal("0"),
        "soli": Decimal("0"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("150.00"),
        "currency": "EUR",
        "venue": "Xetra",
        "realized_gain_ing": None,
        "source_module": "ing",
    },
    "kauf_provision_fractional": {
        "event_id": "ing:100000004.001",
        "type": EventType.BUY,
        "date": date(2024, 6, 3),
        "isin": "IEEXAMPLE051",
        "name": "Example Core World ETF Registered Shs USD (Acc) o.N.",
        "qty": Decimal("1.84000"),
        "price": Decimal("53.500"),
        "gross_amount": Decimal("98.44"),
        "fee": Decimal("1.56"),
        "kapst": Decimal("0"),
        "soli": Decimal("0"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("100.00"),
        "currency": "EUR",
        "venue": "Xetra",
        "realized_gain_ing": None,
        "source_module": "ing",
    },
}


@pytest.mark.parametrize("fixture", sorted(EXPECTED))
def test_kauf_values(fixture: str) -> None:
    (event,) = parse_text(read_fixture(fixture), f"{fixture}.pdf")
    for field, value in EXPECTED[fixture].items():
        assert getattr(event, field) == value, field
    assert event.source_file == f"{fixture}.pdf"


def test_sparplan_title_is_detected_as_a_buy() -> None:
    (event,) = parse_text(read_fixture("kauf_sparplan_fractional"), "x.pdf")
    assert event.type == EventType.BUY


def test_tampered_net_fails_checksum() -> None:
    text = read_fixture("kauf_whole").replace("335,90", "336,00")
    with pytest.raises(ChecksumError) as exc_info:
        parse_text(text, "whole.pdf")
    failed = [check.name for check in exc_info.value.checks if not check.ok]
    assert failed == ["net_amount"]


def test_gunsten_on_a_kauf_fails() -> None:
    text = read_fixture("kauf_whole").replace(
        "Endbetrag zu Ihren Lasten", "Endbetrag zu Ihren Gunsten"
    )
    with pytest.raises(ParseError, match="Gunsten"):
        parse_text(text, "whole.pdf")


def test_foreign_currency_buy_is_unsupported() -> None:
    text = read_fixture("kauf_whole").replace("Kurswert EUR", "Kurswert USD")
    with pytest.raises(UnsupportedDocumentError, match="Foreign-currency"):
        parse_text(text, "whole.pdf")


def test_date_without_time_fails() -> None:
    text = read_fixture("kauf_whole").replace(" um 10:15:30 Uhr", "")
    with pytest.raises(ParseError, match="Ausführungstag"):
        parse_text(text, "whole.pdf")


def test_impossible_time_fails_without_echoing_it() -> None:
    text = read_fixture("kauf_whole").replace("10:15:30", "25:15:30")
    with pytest.raises(ParseError, match="Invalid time") as exc_info:
        parse_text(text, "whole.pdf")
    assert "25:15:30" not in str(exc_info.value)
