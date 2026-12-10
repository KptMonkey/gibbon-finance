import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from builders import ISIN

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.ledger.adjustments import COLUMNS
from gibbon_finance.reconcile import ReconcileReport, main
from gibbon_finance.store import write_events


def buy(event_id: str, qty: str, net: str, date_: date, fee: str = "0") -> Event:
    fee_d = Decimal(fee)
    gross = Decimal(net) - fee_d
    return Event(
        event_id=event_id,
        type=EventType.BUY,
        date=date_,
        isin=ISIN,
        name="Test Inc.",
        qty=Decimal(qty),
        price=gross / Decimal(qty),
        gross_amount=gross,
        fee=fee_d,
        net_amount=Decimal(net),
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )


def sell(event_id: str, qty: str, gross: str, date_: date, fee: str, gain_ing: str) -> Event:
    fee_d, gross_d = Decimal(fee), Decimal(gross)
    return Event(
        event_id=event_id,
        type=EventType.SELL,
        date=date_,
        isin=ISIN,
        name="Test Inc.",
        qty=Decimal(qty),
        price=gross_d / Decimal(qty),
        gross_amount=gross_d,
        fee=fee_d,
        net_amount=gross_d - fee_d,
        currency="EUR",
        realized_gain_ing=Decimal(gain_ing),
        source_module="test",
        source_file="test.csv",
    )


def case_a_events(gain_ing: str) -> list[Event]:
    return [
        buy("b1", "10", "1005.00", date(2024, 1, 10), fee="5.00"),
        buy("b2", "5", "555.00", date(2024, 2, 10), fee="5.00"),
        sell("s1", "12", "1440.00", date(2024, 3, 10), fee="5.00", gain_ing=gain_ing),
    ]


@pytest.fixture
def statement_on_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A statements folder with one PDF, and a parser that says 3 units are held at year end."""
    statements_dir = tmp_path / "auszug"
    statements_dir.mkdir()
    (statements_dir / "depot.pdf").write_bytes(b"")
    statement = Statement(
        statement_id="ing:depot:2024-12-31",
        date=date(2024, 12, 31),
        positions=(
            StatementPosition(isin=ISIN, name="Test Inc.", qty=Decimal("3"), currency="EUR"),
        ),
        source_module="ing",
        source_file="depot.pdf",
    )
    monkeypatch.setattr("gibbon_finance.inputs.ing.parse_statement", lambda path, name: statement)
    return statements_dir


def test_matching_gain_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], statement_on_disk: Path
) -> None:
    events_path = tmp_path / "events.csv"
    write_events(events_path, case_a_events("208.00"))
    adjustments_path = tmp_path / "adjustments.csv"

    code = main([str(events_path), str(adjustments_path), str(statement_on_disk)])
    out = capsys.readouterr().out
    lines = out.splitlines()

    assert code == 0
    assert lines == [
        "events: 2 buys, 1 sells; adjustments: 0",
        "positions: 1 open",
        "sells: 1 exact, 0 within tolerance, 0 mismatched, 0 without ING figure, 0 uncovered",
        "statements: 1; positions: 1 matched, 0 mismatched",
        "verdict: passed",
    ]
    assert "ing:" not in out
    assert ISIN not in out


def test_mismatched_gain_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], statement_on_disk: Path
) -> None:
    events_path = tmp_path / "events.csv"
    write_events(events_path, case_a_events("208.50"))
    adjustments_path = tmp_path / "adjustments.csv"

    code = main([str(events_path), str(adjustments_path), str(statement_on_disk)])
    out = capsys.readouterr().out

    assert code == 1
    assert "1 mismatched" in out
    assert "verdict: failed" in out


def test_verbose_mismatch_shows_event_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events_path = tmp_path / "events.csv"
    write_events(events_path, case_a_events("208.50"))
    adjustments_path = tmp_path / "adjustments.csv"
    statements_dir = tmp_path / "auszug"

    main([str(events_path), str(adjustments_path), str(statements_dir), "--verbose"])
    out = capsys.readouterr().out

    assert "s1" in out


def test_verbose_mismatch_shows_quantity_and_ing_cost(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events_path = tmp_path / "events.csv"
    write_events(events_path, case_a_events("208.50"))

    main(
        [str(events_path), str(tmp_path / "adjustments.csv"), str(tmp_path / "auszug"), "--verbose"]
    )
    out = capsys.readouterr().out

    # Proceeds 1440.00 - 5.00 = 1435.00, minus ING's gain 208.50, for 12 units.
    (line,) = [line for line in out.splitlines() if line.startswith(f"  s1 {ISIN}")]
    assert line.endswith(" 12 1226.50")


def test_bad_adjustments_file_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    events_path = tmp_path / "events.csv"
    write_events(events_path, case_a_events("208.00"))
    adjustments_path = tmp_path / "adjustments.csv"
    adjustments_path.write_text("wrong,header\n", encoding="utf-8")
    statements_dir = tmp_path / "auszug"

    code = main([str(events_path), str(adjustments_path), str(statements_dir)])
    err = capsys.readouterr().err

    assert code == 2
    assert "Unexpected header" in err


@pytest.mark.parametrize(
    ("counts", "code", "text"),
    [
        ({"buys": 0, "sells": 0}, "no_events", "no events"),
        ({"statements": 0}, "no_statements", "no statements"),
        ({"positions_matched": 0}, "no_positions_compared", "no statement positions compared"),
        ({"sells_no_ing_figure": 1}, "no_ing_figure", "no sell has an ING figure"),
        ({}, None, None),
    ],
)
def test_the_reason_for_no_evidence_is_a_code_and_the_cli_text(
    counts: dict[str, int], code: str | None, text: str | None
) -> None:
    enough = {"buys": 1, "sells": 1, "statements": 1, "positions_matched": 1}
    report = ReconcileReport(
        **{
            "adjustments": 0,
            "positions_open": 1,
            "sells_exact": 0,
            "sells_tolerance": 0,
            "sells_mismatched": 0,
            "sells_no_ing_figure": 0,
            "sells_uncovered": 0,
            "positions_mismatched": 0,
            "mismatched_gains": [],
            "uncovered_lines": [],
            "mismatched_positions": [],
        }
        | enough
        | counts
    )

    assert (report.no_evidence_code, report.no_evidence_reason) == (code, text)


def test_no_inputs_exits_three_not_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [str(tmp_path / "events.csv"), str(tmp_path / "adjustments.csv"), str(tmp_path / "auszug")]
    )
    out = capsys.readouterr().out

    assert code == 3
    assert "verdict: no evidence (no events)" in out


def test_events_without_statements_exit_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events_path = tmp_path / "events.csv"
    write_events(events_path, case_a_events("208.00"))

    code = main([str(events_path), str(tmp_path / "adjustments.csv"), str(tmp_path / "auszug")])
    out = capsys.readouterr().out

    assert code == 3
    assert "verdict: no evidence (no statements)" in out


def test_sells_without_ing_figure_exit_three(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], statement_on_disk: Path
) -> None:
    events = case_a_events("208.00")
    events[2] = events[2].model_copy(update={"realized_gain_ing": None})
    events_path = tmp_path / "events.csv"
    write_events(events_path, events)

    code = main([str(events_path), str(tmp_path / "adjustments.csv"), str(statement_on_disk)])
    out = capsys.readouterr().out

    assert code == 3
    assert "verdict: no evidence (no sell has an ING figure)" in out


def test_one_sell_with_figure_and_one_without_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], statement_on_disk: Path
) -> None:
    events = [
        buy("b1", "10", "1005.00", date(2024, 1, 10), fee="5.00"),
        sell("s1", "4", "480.00", date(2024, 3, 10), fee="0", gain_ing="78.00"),
        sell("s2", "3", "330.00", date(2024, 4, 10), fee="0", gain_ing="0.00").model_copy(
            update={"realized_gain_ing": None}
        ),
    ]
    events_path = tmp_path / "events.csv"
    write_events(events_path, events)

    code = main([str(events_path), str(tmp_path / "adjustments.csv"), str(statement_on_disk)])
    out = capsys.readouterr().out

    assert code == 0
    assert "1 without ING figure" in out
    assert "verdict: passed (1 sells unverified)" in out


def test_missing_cost_then_opening_lot_closes_the_gap(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events_path = tmp_path / "events.csv"
    write_events(
        events_path,
        [
            buy("b1", "1", "100.00", date(2024, 1, 10)),
            sell("s1", "2", "300.00", date(2024, 3, 10), fee="0", gain_ing="50.00"),
        ],
    )
    adjustments_path = tmp_path / "adjustments.csv"
    statements_dir = tmp_path / "auszug"

    main([str(events_path), str(adjustments_path), str(statements_dir), "--verbose"])
    out = capsys.readouterr().out
    # ING's gain of 50.00 means the full cost is 250.00. The buy covers 100.00: 150.00 is missing.
    assert f"  s1 {ISIN} 1 150.00" in out

    with adjustments_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerow(
            {
                "kind": "opening_lot",
                "date": "2023-12-01",
                "isin": ISIN,
                "new_isin": "",
                "ratio": "",
                "qty": "1",
                "cost": "150.00",
                "note": "predates the Kauf PDFs",
            }
        )

    main([str(events_path), str(adjustments_path), str(statements_dir), "--verbose"])
    out = capsys.readouterr().out
    assert (
        "sells: 1 exact, 0 within tolerance, 0 mismatched, 0 without ING figure, 0 uncovered" in out
    )


def test_invalid_statement_json_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events_path = tmp_path / "events.csv"
    write_events(events_path, case_a_events("208.00"))
    statements_dir = tmp_path / "auszug"
    statements_dir.mkdir()
    (statements_dir / "bad.json").write_text("{not json", encoding="utf-8")

    code = main([str(events_path), str(tmp_path / "adjustments.csv"), str(statements_dir)])

    assert code == 2
    assert "bad.json" in capsys.readouterr().err
