from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from builders import ISIN

from gibbon_finance.core.errors import ParseError
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.inputs import DuplicateStatementError, load_statements


def statement(day: date, qty: str = "3", statement_id: str | None = None) -> Statement:
    return Statement(
        statement_id=statement_id or f"test:depot:{day.isoformat()}",
        date=day,
        positions=(
            StatementPosition(isin=ISIN, name="Test Inc.", qty=Decimal(qty), currency="EUR"),
        ),
        source_module="test",
        source_file=f"{day.isoformat()}.json",
    )


def write_json(folder: Path, name: str, item: Statement) -> None:
    (folder / name).write_text(item.model_dump_json(), encoding="utf-8")


def test_missing_folder_gives_empty_list(tmp_path: Path) -> None:
    assert load_statements(tmp_path / "nope") == []


def test_json_statements_are_sorted_by_date(tmp_path: Path) -> None:
    write_json(tmp_path, "b.json", statement(date(2024, 6, 30)))
    write_json(tmp_path, "a.json", statement(date(2024, 12, 31)))

    loaded = load_statements(tmp_path)

    assert [item.date for item in loaded] == [date(2024, 6, 30), date(2024, 12, 31)]


def test_same_statement_twice_keeps_one(tmp_path: Path) -> None:
    item = statement(date(2024, 6, 30))
    write_json(tmp_path, "a.json", item)
    write_json(tmp_path, "b.json", item)

    assert load_statements(tmp_path) == [item]


def test_same_id_with_different_positions_raises(tmp_path: Path) -> None:
    write_json(tmp_path, "a.json", statement(date(2024, 6, 30), qty="3"))
    write_json(tmp_path, "b.json", statement(date(2024, 6, 30), qty="4"))

    with pytest.raises(DuplicateStatementError, match="test:depot:2024-06-30"):
        load_statements(tmp_path)


def test_pdf_is_parsed_once_per_file_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fake_parse(path: Path, name: str) -> Statement:
        calls.append(name)
        return statement(date(2024, 6, 30))

    monkeypatch.setattr("gibbon_finance.inputs.ing.parse_statement", fake_parse)
    (tmp_path / "depot.pdf").write_bytes(b"%PDF one")

    load_statements(tmp_path)
    load_statements(tmp_path)
    assert calls == ["depot.pdf"]

    # A changed file (new size) is parsed again.
    (tmp_path / "depot.pdf").write_bytes(b"%PDF one, changed")
    load_statements(tmp_path)
    assert calls == ["depot.pdf", "depot.pdf"]


def test_invalid_json_raises_parse_error_without_the_content(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text('{"secret": "do-not-print", ', encoding="utf-8")

    with pytest.raises(ParseError) as caught:
        load_statements(tmp_path)

    assert "bad.json" in str(caught.value)
    assert "do-not-print" not in str(caught.value)


def test_json_with_a_bad_field_names_the_field_not_the_value(tmp_path: Path) -> None:
    item = (
        statement(date(2024, 6, 30))
        .model_dump_json()
        .replace('"date":"2024-06-30"', '"date":"nope"')
    )
    (tmp_path / "bad.json").write_text(item, encoding="utf-8")

    with pytest.raises(ParseError) as caught:
        load_statements(tmp_path)

    assert "date" in str(caught.value)
    assert "nope" not in str(caught.value)
