import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from gibbon_finance.ledger.adjustments import (
    COLUMNS,
    Adjustment,
    AdjustmentsError,
    read_adjustments,
)


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def split_row(**overrides: str) -> dict[str, str]:
    row = {
        "kind": "split",
        "date": "2020-08-31",
        "isin": "USEXAMPLE049",
        "new_isin": "",
        "ratio": "4",
        "qty": "",
        "cost": "",
        "note": "Example Devices 4:1 split",
    }
    row.update(overrides)
    return row


def isin_change_row(**overrides: str) -> dict[str, str]:
    row = {
        "kind": "isin_change",
        "date": "2024-01-01",
        "isin": "CAEXAMPLE078",
        "new_isin": "CAEXAMPLE904",
        "ratio": "0.1",
        "qty": "",
        "cost": "",
        "note": "Registered Shares New o.N.",
    }
    row.update(overrides)
    return row


def opening_lot_row(**overrides: str) -> dict[str, str]:
    row = {
        "kind": "opening_lot",
        "date": "2019-05-01",
        "isin": "USEXAMPLE049",
        "new_isin": "",
        "ratio": "",
        "qty": "5",
        "cost": "250.00",
        "note": "Predates the Kauf PDFs",
    }
    row.update(overrides)
    return row


def test_missing_file_is_empty(tmp_path: Path) -> None:
    assert read_adjustments(tmp_path / "adjustments.csv") == []


def test_split_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [split_row()])
    (adjustment,) = read_adjustments(path)
    assert adjustment == Adjustment(
        kind="split",
        date=date(2020, 8, 31),
        isin="USEXAMPLE049",
        new_isin=None,
        ratio=Decimal("4"),
        qty=None,
        cost=None,
        note="Example Devices 4:1 split",
    )


def test_isin_change_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [isin_change_row()])
    (adjustment,) = read_adjustments(path)
    assert adjustment == Adjustment(
        kind="isin_change",
        date=date(2024, 1, 1),
        isin="CAEXAMPLE078",
        new_isin="CAEXAMPLE904",
        ratio=Decimal("0.1"),
        qty=None,
        cost=None,
        note="Registered Shares New o.N.",
    )


def test_opening_lot_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [opening_lot_row()])
    (adjustment,) = read_adjustments(path)
    assert adjustment == Adjustment(
        kind="opening_lot",
        date=date(2019, 5, 1),
        isin="USEXAMPLE049",
        new_isin=None,
        ratio=None,
        qty=Decimal("5"),
        cost=Decimal("250.00"),
        note="Predates the Kauf PDFs",
    )


def test_split_without_ratio_fails(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [split_row(ratio="")])
    with pytest.raises(AdjustmentsError, match=r"Line 2.*ratio"):
        read_adjustments(path)


def test_opening_lot_with_ratio_fails(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [opening_lot_row(ratio="7")])
    with pytest.raises(AdjustmentsError, match=r"Line 2.*ratio") as exc_info:
        read_adjustments(path)
    assert "7" not in str(exc_info.value)


def test_empty_note_fails(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [split_row(note="")])
    with pytest.raises(AdjustmentsError, match=r"Line 2.*note"):
        read_adjustments(path)


def test_wrong_header_fails(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    path.write_text("kind,date,isin,note\n", encoding="utf-8")
    with pytest.raises(AdjustmentsError, match="Unexpected header"):
        read_adjustments(path)


def test_extra_cell_fails_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [split_row()])
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[1] += ",extra"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(AdjustmentsError, match="Line 2: too many cells"):
        read_adjustments(path)


def test_isin_typo_in_new_isin_fails_naming_the_field(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    write_rows(path, [isin_change_row(new_isin="TYPO")])
    with pytest.raises(AdjustmentsError, match=r"Line 2.*new_isin") as exc_info:
        read_adjustments(path)
    assert "TYPO" not in str(exc_info.value)


def test_direct_construction_checks_kind_rules_for_omitted_fields() -> None:
    base = dict(date=date(2020, 8, 31), isin="USEXAMPLE049", note="x")
    with pytest.raises(ValidationError, match="split requires ratio"):
        Adjustment(kind="split", **base)
    with pytest.raises(ValidationError, match="opening_lot requires qty"):
        Adjustment(kind="opening_lot", **base)
    with pytest.raises(ValidationError, match="isin_change requires new_isin"):
        Adjustment(kind="isin_change", ratio=Decimal("1"), **base)


def test_a_file_that_is_not_utf_8_is_named_without_its_bytes(tmp_path: Path) -> None:
    path = tmp_path / "adjustments.csv"
    path.write_bytes(
        ",".join(COLUMNS).encode() + b"\nsplit,2020-08-31," + "Müller".encode("cp1252")
    )

    with pytest.raises(AdjustmentsError) as error:
        read_adjustments(path)

    assert str(error.value) == "adjustments.csv: not UTF-8 text"
