from datetime import date
from decimal import Decimal

from builders import ISIN, make_buy

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.ledger.fifo import Ledger, Position, build_ledger
from gibbon_finance.ledger.reconcile import check_gains, check_statement


def sell(
    event_id: str,
    isin: str,
    qty: str,
    gross: str,
    date_: date,
    fee: str = "0",
    gain_ing: str | None = None,
) -> Event:
    fee_d = Decimal(fee)
    gross_d = Decimal(gross)
    return Event(
        event_id=event_id,
        type=EventType.SELL,
        date=date_,
        isin=isin,
        name=f"{isin} Name",
        qty=Decimal(qty),
        price=gross_d / Decimal(qty),
        gross_amount=gross_d,
        fee=fee_d,
        net_amount=gross_d - fee_d,
        currency="EUR",
        realized_gain_ing=Decimal(gain_ing) if gain_ing is not None else None,
        source_module="test",
        source_file="test.csv",
    )


def case_a_events(gain_ing: str | None) -> list[Event]:
    return [
        make_buy("b1", ISIN, "10", "1005.00", date(2024, 1, 10), fee="5.00"),
        make_buy("b2", ISIN, "5", "555.00", date(2024, 2, 10), fee="5.00"),
        sell("s1", ISIN, "12", "1440.00", date(2024, 3, 10), fee="5.00", gain_ing=gain_ing),
    ]


def test_gain_exact() -> None:
    ledger = build_ledger(case_a_events("208.00"), [])
    (check,) = check_gains(ledger)
    assert check.status == "exact"


def test_gain_within_tolerance_for_two_lots() -> None:
    ledger = build_ledger(case_a_events("208.01"), [])
    (check,) = check_gains(ledger)
    assert check.status == "tolerance"


def test_gain_mismatch() -> None:
    ledger = build_ledger(case_a_events("208.03"), [])
    (check,) = check_gains(ledger)
    assert check.status == "mismatch"


def test_gain_no_ing_figure() -> None:
    ledger = build_ledger(case_a_events(None), [])
    (check,) = check_gains(ledger)
    assert check.status == "no_ing_figure"


def test_gain_within_tolerance_for_one_lot() -> None:
    events = [
        make_buy("b1", ISIN, "3", "100.00", date(2024, 1, 1)),
        sell("s1", ISIN, "1", "40.00", date(2024, 1, 2), gain_ing="6.66"),
    ]
    ledger = build_ledger(events, [])
    (check,) = check_gains(ledger)
    assert check.status == "tolerance"


def test_statement_quantity_matches_at_printed_precision() -> None:
    ledger = Ledger(
        positions={
            "DEEXAMPLE094": Position(
                isin="DEEXAMPLE094", name="X", qty=Decimal("3"), cost=Decimal("0"), lots=[]
            )
        },
        disposals=[],
        uncovered=[],
    )
    statement = Statement(
        statement_id="test:depot:2024-01-01",
        date=date(2024, 1, 1),
        positions=(
            StatementPosition(isin="DEEXAMPLE094", name="X", qty=Decimal("3.00"), currency="EUR"),
        ),
        source_module="test",
        source_file="test.pdf",
    )
    (check,) = check_statement(ledger, statement)
    assert check.ok


def test_statement_quantity_matches_fractional_printed_precision() -> None:
    ledger = Ledger(
        positions={
            "DEEXAMPLE094": Position(
                isin="DEEXAMPLE094", name="X", qty=Decimal("3.12558"), cost=Decimal("0"), lots=[]
            )
        },
        disposals=[],
        uncovered=[],
    )
    statement = Statement(
        statement_id="test:depot:2024-01-01",
        date=date(2024, 1, 1),
        positions=(
            StatementPosition(isin="DEEXAMPLE094", name="X", qty=Decimal("3.126"), currency="EUR"),
        ),
        source_module="test",
        source_file="test.pdf",
    )
    (check,) = check_statement(ledger, statement)
    assert check.ok


def test_statement_quantity_mismatch_at_printed_precision() -> None:
    ledger = Ledger(
        positions={
            "DEEXAMPLE094": Position(
                isin="DEEXAMPLE094", name="X", qty=Decimal("3.12558"), cost=Decimal("0"), lots=[]
            )
        },
        disposals=[],
        uncovered=[],
    )
    statement = Statement(
        statement_id="test:depot:2024-01-01",
        date=date(2024, 1, 1),
        positions=(
            StatementPosition(isin="DEEXAMPLE094", name="X", qty=Decimal("3.125"), currency="EUR"),
        ),
        source_module="test",
        source_file="test.pdf",
    )
    (check,) = check_statement(ledger, statement)
    assert not check.ok


def test_isin_only_on_statement_is_mismatch_with_zero_ours() -> None:
    ledger = Ledger(positions={}, disposals=[], uncovered=[])
    statement = Statement(
        statement_id="test:depot:2024-01-01",
        date=date(2024, 1, 1),
        positions=(
            StatementPosition(isin="DEEXAMPLE094", name="X", qty=Decimal("1"), currency="EUR"),
        ),
        source_module="test",
        source_file="test.pdf",
    )
    (check,) = check_statement(ledger, statement)
    assert not check.ok
    assert check.ours == Decimal("0")


def test_isin_only_in_ours_is_mismatch_with_no_statement() -> None:
    ledger = Ledger(
        positions={
            "DEEXAMPLE094": Position(
                isin="DEEXAMPLE094", name="X", qty=Decimal("1"), cost=Decimal("0"), lots=[]
            )
        },
        disposals=[],
        uncovered=[],
    )
    statement = Statement(
        statement_id="test:depot:2024-01-01",
        date=date(2024, 1, 1),
        positions=(),
        source_module="test",
        source_file="test.pdf",
    )
    (check,) = check_statement(ledger, statement)
    assert not check.ok
    assert check.statement is None
