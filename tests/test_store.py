from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.store import StoreConflictError, StoreError, read_events, upsert, write_events


def make_event(**overrides: object) -> Event:
    defaults: dict[str, object] = dict(
        event_id="ing:1.001",
        type=EventType.BUY,
        date=date(2024, 3, 11),
        isin="USEXAMPLE023",
        name="Example Games Inc",
        qty=Decimal("4.00"),
        price=Decimal("82.50"),
        gross_amount=Decimal("330.00"),
        fee=Decimal("5.90"),
        net_amount=Decimal("335.90"),
        currency="EUR",
        venue="Direkthandel",
        source_module="ing",
        source_file="a.pdf",
    )
    defaults.update(overrides)
    return Event(**defaults)


def test_read_missing_file_is_empty(tmp_path: Path) -> None:
    assert read_events(tmp_path / "events.csv") == []


def test_round_trip_preserves_fields_and_decimal_text(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    # 4 × 37.50 with no fee keeps every check true, so the decimal text is what is tested.
    flat = dict(price=Decimal("37.50"), gross_amount=Decimal("150.00"), fee=Decimal("0"))
    e1 = make_event(event_id="ing:1.001", net_amount=Decimal("150.00"), **flat)
    e2 = make_event(
        event_id="ing:2.001", date=date(2024, 3, 12), net_amount=Decimal("150.0"), **flat
    )
    write_events(path, [e1, e2])

    back = read_events(path)
    assert back == [e1, e2]
    text = path.read_text(encoding="utf-8")
    assert "150.00" in text
    assert "150.0\n" in text or "150.0," in text


def test_row_order_is_date_then_event_id(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    e1 = make_event(event_id="ing:2.001", date=date(2024, 3, 12))
    e2 = make_event(event_id="ing:1.001", date=date(2024, 3, 11))
    write_events(path, [e1, e2])
    back = read_events(path)
    assert [event.event_id for event in back] == ["ing:1.001", "ing:2.001"]


def test_upsert_twice_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    events = [make_event(event_id="ing:1.001"), make_event(event_id="ing:2.001")]

    first = upsert(path, events)
    assert (first.added, first.unchanged) == (2, 0)
    before = path.read_bytes()

    second = upsert(path, events)
    assert (second.added, second.unchanged) == (0, 2)
    assert path.read_bytes() == before


def test_upsert_treats_same_trade_different_filename_as_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    first = upsert(path, [make_event(event_id="ing:1.001", source_file="a.pdf")])
    assert (first.added, first.unchanged) == (1, 0)

    second = upsert(path, [make_event(event_id="ing:1.001", source_file="b.pdf")])
    assert (second.added, second.unchanged) == (0, 1)
    (stored,) = read_events(path)
    assert stored.source_file == "a.pdf"


def test_upsert_conflict_raises_and_writes_nothing(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    upsert(path, [make_event(event_id="ing:1.001", net_amount=Decimal("335.90"))])
    before = path.read_bytes()

    with pytest.raises(StoreConflictError) as exc_info:
        upsert(path, [make_event(event_id="ing:1.001", net_amount=Decimal("336.39"))])
    assert exc_info.value.conflicts == {"ing:1.001": ["net_amount"]}
    assert path.read_bytes() == before


def test_corrupt_row_raises_store_error(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    write_events(path, [make_event()])
    text = path.read_text(encoding="utf-8").replace("USEXAMPLE023", "not-an-isin")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(StoreError, match="Line 2"):
        read_events(path)


def test_duplicate_event_id_raises_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    write_events(path, [make_event(event_id="ing:1.001"), make_event(event_id="ing:2.001")])
    text = path.read_text(encoding="utf-8").replace("ing:2.001", "ing:1.001")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(StoreError, match="Line 3: duplicate event_id"):
        read_events(path)


def test_failed_check_names_the_check_not_the_value(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    write_events(path, [make_event()])
    # 335.90 is gross + fee. 999.00 as the net amount breaks the net checksum.
    text = path.read_text(encoding="utf-8").replace("335.90", "999.00")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(StoreError, match="Line 2: failed check net_amount") as exc_info:
        read_events(path)
    assert "999" not in str(exc_info.value)


def test_extra_cell_raises_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    write_events(path, [make_event()])
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[1] += ",extra"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(StoreError, match="Line 2: too many cells"):
        read_events(path)


def test_unexpected_header_raises(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    write_events(path, [make_event()])
    header, rest = path.read_text(encoding="utf-8").split("\n", 1)
    path.write_text(header.replace("net_amount", "net") + "\n" + rest, encoding="utf-8")
    with pytest.raises(StoreError, match="Unexpected header"):
        read_events(path)


def test_a_store_that_is_not_utf_8_is_named_without_its_bytes(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    path.write_bytes(b"event_id,type\nMissing," + "Müller".encode("cp1252") + b"\n")

    with pytest.raises(StoreError) as error:
        read_events(path)

    assert str(error.value) == "events.csv: not UTF-8 text"
