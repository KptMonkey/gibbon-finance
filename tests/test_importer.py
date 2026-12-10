from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.importer import import_folder, main
from gibbon_finance.modules.ing import pdf as pdf_module
from gibbon_finance.store import read_events

FIXTURES = Path(__file__).parent / "fixtures" / "ing"


def read_fixture(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


def make_pdf(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"%PDF-fake")


def patch_text_by_stem(monkeypatch: pytest.MonkeyPatch, texts: dict[str, str]) -> None:
    monkeypatch.setattr(pdf_module, "extract_text", lambda pdf: texts[Path(pdf).stem])


def test_import_and_reimport_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "raw"
    store = tmp_path / "events.csv"
    make_pdf(root / "ing" / "kauf_whole.pdf")
    make_pdf(root / "ing" / "verkauf_quellensteuer.pdf")
    patch_text_by_stem(
        monkeypatch,
        {
            "kauf_whole": read_fixture("kauf_whole"),
            "verkauf_quellensteuer": read_fixture("verkauf_quellensteuer"),
        },
    )

    report = import_folder(root, store)
    assert (report.files, report.parsed, report.failed) == (2, 2, 0)
    assert (report.added, report.unchanged) == (2, 0)
    assert len(read_events(store)) == 2

    again = import_folder(root, store)
    assert (again.added, again.unchanged) == (0, 2)
    assert len(read_events(store)) == 2


def test_a_statement_the_dashboard_would_reject_fails_the_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "raw"
    store = tmp_path / "events.csv"
    make_pdf(root / "ing" / "kauf_whole.pdf")
    make_pdf(root / "ing" / "auszug_cut.pdf")
    statement = read_fixture("depotauszug_1")
    cut = statement[: statement.index("\n", statement.index("Übertrag Kurswert"))]
    patch_text_by_stem(monkeypatch, {"kauf_whole": read_fixture("kauf_whole"), "auszug_cut": cut})

    report = import_folder(root, store)

    assert (report.files, report.parsed, report.failed) == (2, 1, 1)
    assert not store.exists()
    name, error_class, _message = report.failures[0]
    assert (name, error_class) == ("auszug_cut.pdf", "ParseError")


def test_a_good_statement_is_counted_as_parsed_and_adds_no_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "raw"
    store = tmp_path / "events.csv"
    make_pdf(root / "ing" / "auszug.pdf")
    patch_text_by_stem(monkeypatch, {"auszug": read_fixture("depotauszug_1")})

    report = import_folder(root, store)

    assert (report.files, report.parsed, report.failed, report.added) == (1, 1, 0, 0)


def test_store_with_old_header_exits_two_with_a_clear_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "raw"
    store = tmp_path / "events.csv"
    make_pdf(root / "ing" / "kauf_whole.pdf")
    patch_text_by_stem(monkeypatch, {"kauf_whole": read_fixture("kauf_whole")})
    store.write_text("event_id,type,date\n", encoding="utf-8")

    code = main([str(root), str(store)])
    err = capsys.readouterr().err

    assert code == 2
    assert "Delete the file and run just import" in err


def test_one_bad_file_fails_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "raw"
    store = tmp_path / "events.csv"
    make_pdf(root / "ing" / "ok.pdf")
    make_pdf(root / "ing" / "bad.pdf")
    patch_text_by_stem(monkeypatch, {"ok": read_fixture("kauf_whole"), "bad": "garbage"})

    report = import_folder(root, store)
    assert report.failed == 1
    assert not store.exists()
    name, error_class, _message = report.failures[0]
    assert name == "bad.pdf"
    assert error_class == "UnsupportedDocumentError"


def test_unknown_module_folder_fails_naming_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "raw"
    store = tmp_path / "events.csv"
    make_pdf(root / "unknownbank" / "x.pdf")
    patch_text_by_stem(monkeypatch, {})

    report = import_folder(root, store)
    assert report.failed == 1
    name, error_class, message = report.failures[0]
    assert name == "x.pdf"
    assert error_class == "ParseError"
    assert "unknownbank" in message


def test_two_conflicting_statements_for_one_date_fail_the_import(tmp_path: Path) -> None:
    root = tmp_path / "raw"
    store = tmp_path / "events.csv"
    folder = root / "ing" / "auszug"
    folder.mkdir(parents=True)
    for name, qty in (("a.json", "3"), ("b.json", "4")):
        (folder / name).write_text(statement_json(qty), encoding="utf-8")

    report = import_folder(root, store)

    assert report.failed == 1
    assert not store.exists()
    _name, error_class, message = report.failures[0]
    assert error_class == "DuplicateStatementError"
    assert "ing:depot:2024-12-31" in message


def statement_json(qty: str) -> str:
    return Statement(
        statement_id="ing:depot:2024-12-31",
        date=date(2024, 12, 31),
        positions=(
            StatementPosition(
                isin="USEXAMPLE049", name="Test Inc.", qty=Decimal(qty), currency="EUR"
            ),
        ),
        source_module="ing",
        source_file="a.json",
    ).model_dump_json()
