import re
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
    "verkauf_kapst": {
        "event_id": "ing:100000005.001",
        "type": EventType.SELL,
        "date": date(2024, 5, 17),
        "time": time(21, 0, 41),
        "isin": "USEXAMPLE049",
        "name": "Example Devices Inc. Registered Shares o.N.",
        "qty": Decimal("3.00"),
        "price": Decimal("200.00"),
        "gross_amount": Decimal("600.00"),
        "fee": Decimal("6.00"),
        "kapst": Decimal("50.00"),
        "soli": Decimal("2.75"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("541.25"),
        "currency": "EUR",
        "venue": "Direkthandel",
        "realized_gain_ing": Decimal("200.00"),
        "source_module": "ing",
    },
    "verkauf_quellensteuer": {
        "event_id": "ing:100000007.001",
        "type": EventType.SELL,
        "date": date(2024, 5, 22),
        "isin": "KYEXAMPLE089",
        "name": "Example Commerce Inc. Registered Shares A o.N.",
        "qty": Decimal("20.00"),
        "price": Decimal("45.005"),
        "gross_amount": Decimal("900.10"),
        "fee": Decimal("7.00"),
        "kapst": Decimal("18.00"),
        "soli": Decimal("0.99"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("874.11"),
        "currency": "EUR",
        "venue": "Direkthandel",
        "realized_gain_ing": Decimal("76.00"),
        "source_module": "ing",
    },
    "verkauf_courtage": {
        "event_id": "ing:100000006.001",
        "type": EventType.SELL,
        "date": date(2024, 8, 9),
        "isin": "CAEXAMPLE078",
        "name": "Example Biotech Corp. Registered Shares New o.N.",
        "qty": Decimal("6000.00"),
        "price": Decimal("0.002"),
        "gross_amount": Decimal("12.00"),
        "fee": Decimal("7.60"),
        "kapst": Decimal("0"),
        "soli": Decimal("0"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("4.40"),
        "currency": "EUR",
        "venue": "München",
        "realized_gain_ing": Decimal("-1000.00"),
        "source_module": "ing",
    },
    "verkauf_zwischensumme": {
        "event_id": "ing:100000009.001",
        "type": EventType.SELL,
        "date": date(2024, 7, 15),
        "isin": "IEEXAMPLE069",
        "name": "Example Emerging ETF USD(Acc) Registered Shs Acc. USD o.N.",
        "qty": Decimal("0.03810"),
        "price": Decimal("41.200"),
        "gross_amount": Decimal("1.57"),
        "fee": Decimal("0"),
        "kapst": Decimal("0"),
        "soli": Decimal("0"),
        "withholding_tax": Decimal("0"),
        "net_amount": Decimal("1.57"),
        "currency": "EUR",
        "venue": "Direktgeschäft Inl.",
        "realized_gain_ing": None,
        "source_module": "ing",
    },
}


@pytest.mark.parametrize("fixture", sorted(EXPECTED))
def test_verkauf_values(fixture: str) -> None:
    (event,) = parse_text(read_fixture(fixture), f"{fixture}.pdf")
    for field, value in EXPECTED[fixture].items():
        assert getattr(event, field) == value, field
    assert event.source_file == f"{fixture}.pdf"


def test_tampered_net_fails_checksum() -> None:
    text = read_fixture("verkauf_quellensteuer").replace("874,11", "874,21")
    with pytest.raises(ChecksumError) as exc_info:
        parse_text(text, "quellensteuer.pdf")
    failed = [check.name for check in exc_info.value.checks if not check.ok]
    assert failed == ["net_amount"]


def test_unknown_cost_line_fails_loudly() -> None:
    text = read_fixture("verkauf_quellensteuer").replace(
        "Provision EUR 7,00\n", "Provision EUR 7,00\nSpesen EUR 1,00\n"
    )
    with pytest.raises(ParseError, match="Unknown line in cost block"):
        parse_text(text, "quellensteuer.pdf")


def test_missing_order_number_fails() -> None:
    text = re.sub(r"^Ordernummer .*\n", "", read_fixture("verkauf_quellensteuer"), flags=re.M)
    with pytest.raises(ParseError, match="Ordernummer"):
        parse_text(text, "quellensteuer.pdf")


def test_missing_realized_gain_is_none() -> None:
    text = re.sub(r"^Veräußerungsgewinn .*\n", "", read_fixture("verkauf_kapst"), flags=re.M)
    (event,) = parse_text(text, "kapst.pdf")
    assert event.realized_gain_ing is None


def test_veraeusserungsverlust_is_negative_decimal() -> None:
    (event,) = parse_text(read_fixture("verkauf_courtage"), "courtage.pdf")
    assert event.realized_gain_ing == Decimal("-1000.00")
    assert str(event.realized_gain_ing) == "-1000.00"


def test_veraeusserungsverlust_with_wrong_sign_fails() -> None:
    text = read_fixture("verkauf_courtage").replace(
        "Veräußerungsverlust nach Differenzmethode -1.000,00 EUR",
        "Veräußerungsverlust nach Differenzmethode 1.000,00 EUR",
    )
    with pytest.raises(ParseError, match="Sign of"):
        parse_text(text, "courtage.pdf")


def test_unknown_document_is_unsupported() -> None:
    with pytest.raises(UnsupportedDocumentError, match="Unknown ING document"):
        parse_text("Kontoauszug\nSaldo 1,00 EUR", "other.pdf")


def test_foreign_currency_sell_is_unsupported() -> None:
    text = read_fixture("verkauf_kapst").replace("Kurswert EUR", "Kurswert USD")
    with pytest.raises(UnsupportedDocumentError, match="Foreign-currency"):
        parse_text(text, "kapst.pdf")


def test_date_without_time_fails() -> None:
    text = read_fixture("verkauf_kapst").replace(" um 21:00:41 Uhr", "")
    with pytest.raises(ParseError, match="Ausführungstag"):
        parse_text(text, "kapst.pdf")
