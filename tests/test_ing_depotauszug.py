import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.core.errors import ChecksumError, ParseError, UnsupportedDocumentError
from gibbon_finance.modules.ing import parse_statement_text, parse_text

FIXTURES = Path(__file__).parent / "fixtures" / "ing"


def read_fixture(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


def test_statement_parses_to_no_events() -> None:
    assert parse_text(read_fixture("depotauszug_1"), "x.pdf") == []


def test_statement_date_and_position_count() -> None:
    statement = parse_statement_text(read_fixture("depotauszug_2"), "x.pdf")
    assert statement.date == date(2024, 6, 30)
    assert len(statement.positions) == 6


def test_statement_whole_quantity_position() -> None:
    statement = parse_statement_text(read_fixture("depotauszug_2"), "x.pdf")
    bat = next(p for p in statement.positions if p.isin == "GBEXAMPLE127")
    assert bat.name == "Example Consumer PLC Registered Shares LS -,25"
    assert bat.qty == Decimal("60")
    assert bat.currency == "EUR"
    assert bat.price == Decimal("29.50")
    assert bat.market_value == Decimal("1770.00")


def test_statement_fractional_quantity_position() -> None:
    statement = parse_statement_text(read_fixture("depotauszug_2"), "x.pdf")
    etf = next(p for p in statement.positions if p.isin == "DEEXAMPLE011")
    assert etf.name == "Example Europe 600 ETF DE Inhaber-Anteile"
    assert etf.qty == Decimal("40.12345")
    assert etf.price == Decimal("50.00")
    assert etf.market_value == Decimal("2006.17")


def test_foreign_currency_price_position_keeps_qty_and_market_value() -> None:
    statement = parse_statement_text(read_fixture("depotauszug_4"), "x.pdf")
    champignon = next(p for p in statement.positions if p.isin == "CAEXAMPLE201")
    assert champignon.qty == Decimal("800")
    assert champignon.currency == "EUR"
    assert champignon.market_value == Decimal("320.00")
    assert champignon.price is None


def test_tampered_market_value_raises_checksum_error() -> None:
    tampered = read_fixture("depotauszug_2").replace("1.770,00 EUR", "1.770,40 EUR")
    with pytest.raises(ChecksumError):
        parse_statement_text(tampered, "x.pdf")


def test_a_failed_check_does_not_name_an_isin() -> None:
    text = read_fixture("depotauszug_2")
    isins = re.findall(r"ISIN \(WKN\): ([A-Z0-9]{12})", text)
    assert isins
    with pytest.raises(ChecksumError) as exc_info:
        parse_statement_text(text.replace("1.770,00 EUR", "1.770,40 EUR"), "x.pdf")
    failed = [check.name for check in exc_info.value.checks if not check.ok]
    assert failed
    assert not any(isin in name for name in failed for isin in isins)
    assert not any(isin in str(exc_info.value) for isin in isins)


def test_parse_statement_text_on_trade_document_is_unsupported() -> None:
    with pytest.raises(UnsupportedDocumentError):
        parse_statement_text(read_fixture("kauf_whole"), "x.pdf")


@pytest.mark.parametrize(
    "name", ["depotauszug_1", "depotauszug_2", "depotauszug_3", "depotauszug_4"]
)
def test_fixture_statements_pass_all_checks(name: str) -> None:
    statement = parse_statement_text(read_fixture(name), "x.pdf")
    assert len(statement.positions) > 0


def test_statement_cut_after_subtotal_fails() -> None:
    text = read_fixture("depotauszug_1")
    end_of_subtotal = text.index("\n", text.index("Übertrag Kurswert"))
    with pytest.raises(ParseError, match="without a final total line"):
        parse_statement_text(text[:end_of_subtotal], "x.pdf")


def test_wrong_position_count_raises_checksum_error() -> None:
    tampered = read_fixture("depotauszug_1").replace("Anzahl Posten: 9", "Anzahl Posten: 8")
    with pytest.raises(ChecksumError) as exc_info:
        parse_statement_text(tampered, "x.pdf")
    failed = [check.name for check in exc_info.value.checks if not check.ok]
    assert failed == ["position_count"]


def test_removed_position_with_adjusted_total_fails_position_count() -> None:
    lines = read_fixture("depotauszug_2").splitlines()
    isin_index = next(i for i, line in enumerate(lines) if "GBEXAMPLE127" in line)
    start = max(i for i in range(isin_index) if " Stück " in lines[i])
    end = isin_index + 1
    while lines[end].startswith(("Verwahrart:", "Lagerland:")):
        end += 1
    del lines[start:end]
    # 22.556,82 - 1.770,00 (the removed market value) = 20.786,82, so only the count can fail.
    text = "\n".join(lines).replace("22.556,82 EUR", "20.786,82 EUR")
    with pytest.raises(ChecksumError) as exc_info:
        parse_statement_text(text, "x.pdf")
    failed = [check.name for check in exc_info.value.checks if not check.ok]
    assert failed == ["position_count"]
