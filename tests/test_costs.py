from decimal import Decimal

import pytest

from gibbon_finance.core.errors import ParseError
from gibbon_finance.modules.ing.costs import parse_cost_block, verify_subtotal


def test_fee_sums_all_three_labels() -> None:
    lines = ["Courtage EUR 0,75", "Handelsplatzgebühr EUR 1,90", "Provision EUR 4,93"]
    costs = parse_cost_block(lines, "EUR")
    assert costs.fee == Decimal("7.58")
    assert costs.kapst == Decimal("0")
    assert costs.soli == Decimal("0")
    assert costs.subtotal is None


def test_kapst_and_soli_unchanged() -> None:
    lines = [
        "Provision EUR 6,00",
        "Kapitalertragsteuer 25,00 % EUR 50,00",
        "Solidaritätszuschlag 5,50 % EUR 2,75",
    ]
    costs = parse_cost_block(lines, "EUR")
    assert costs.fee == Decimal("6.00")
    assert costs.kapst == Decimal("50.00")
    assert costs.soli == Decimal("2.75")


def test_zwischensumme_alone_has_zero_fee() -> None:
    costs = parse_cost_block(["Zwischensumme EUR 1,57"], "EUR")
    assert costs.fee == Decimal("0")
    assert costs.subtotal == Decimal("1.57")


def test_unknown_line_raises_without_echoing_it() -> None:
    with pytest.raises(ParseError, match="Unknown line in cost block") as raised:
        parse_cost_block(["Spesen EUR 1,00"], "EUR")
    assert "Spesen" not in str(raised.value)


def test_wrong_currency_raises() -> None:
    with pytest.raises(ParseError, match="Provision is not in EUR") as raised:
        parse_cost_block(["Provision USD 1,00"], "EUR")
    assert "USD" not in str(raised.value)


def test_verify_subtotal_debit_matches_gross_plus_fee() -> None:
    lines = ["Provision EUR 1,56", "Zwischensumme EUR 100,00"]
    costs = parse_cost_block(lines, "EUR")
    verify_subtotal(Decimal("98.44"), costs, direction="debit")


def test_verify_subtotal_credit_matches_gross_minus_costs() -> None:
    costs = parse_cost_block(["Zwischensumme EUR 1,57"], "EUR")
    verify_subtotal(Decimal("1.57"), costs, direction="credit")


def test_verify_subtotal_mismatch_raises() -> None:
    lines = ["Provision EUR 1,00", "Zwischensumme EUR 100,00"]
    costs = parse_cost_block(lines, "EUR")
    with pytest.raises(ParseError, match="Zwischensumme does not match"):
        verify_subtotal(Decimal("50.00"), costs, direction="debit")
