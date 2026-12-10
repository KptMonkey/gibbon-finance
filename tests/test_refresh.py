"""The Import button's three steps. No test here starts a real fetch."""

import shutil
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from gibbon_finance import refresh as refresh_module
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.market.securities import read_securities
from gibbon_finance.modules.ing import pdf as pdf_module
from gibbon_finance.refresh import FETCH_FAILED, FetchResult, refresh
from gibbon_finance.store import StoreConflictError, read_events, write_events

FIXTURES = Path(__file__).parent / "fixtures" / "ing"
DEMO = Path(__file__).parent / "fixtures" / "demo"


class FakeFetch:
    def __init__(self, result: FetchResult | None = None) -> None:
        self.calls: list[Path] = []
        self.stored_events: list[int] = []
        self.result = result or FetchResult(ok=1)

    def __call__(self, data_dir: Path) -> FetchResult:
        self.calls.append(data_dir)
        self.stored_events.append(len(read_events(data_dir / "events.csv")))
        return self.result


def add_pdfs(data_dir: Path, monkeypatch: pytest.MonkeyPatch, texts: dict[str, str]) -> None:
    """Fake PDFs under raw/ing whose text is the given text, by file stem."""
    folder = data_dir / "raw" / "ing"
    folder.mkdir(parents=True, exist_ok=True)
    for stem in texts:
        (folder / f"{stem}.pdf").write_bytes(b"%PDF-fake")
    monkeypatch.setattr(pdf_module, "extract_text", lambda pdf: texts[Path(pdf).stem])


def read_fixture(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


def snapshot(folder: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def test_the_fetch_runs_once_after_the_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_pdfs(tmp_path, monkeypatch, {"buy": read_fixture("kauf_whole")})
    fake = FakeFetch(FetchResult(ok=2, failed=["BBB.DE"]))

    report = refresh(tmp_path, demo=False, run_fetch=fake)

    assert fake.calls == [tmp_path]
    assert fake.stored_events == [1]
    assert (report.files, report.added, report.failed) == (1, 1, 0)
    assert report.prices_status == "fetched"
    assert (report.prices_ok, report.prices_failed, report.prices_error) == (2, ["BBB.DE"], None)


def test_a_new_security_gets_a_blank_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    add_pdfs(tmp_path, monkeypatch, {"buy": read_fixture("kauf_whole")})

    report = refresh(tmp_path, demo=False, run_fetch=FakeFetch())

    assert (report.securities_added, report.securities_without_ticker) == (1, 1)
    assert report.securities_error is None
    (security,) = read_securities(tmp_path / "securities.csv").values()
    assert security.ticker is None


def test_a_failed_file_writes_nothing_and_does_not_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_pdfs(tmp_path, monkeypatch, {"ok": read_fixture("kauf_whole"), "bad": "garbage"})
    # A stored trade: without the stop, there would be something to add and to fetch.
    write_events(tmp_path / "events.csv", [stored_buy()])
    before = snapshot(tmp_path)
    fake = FakeFetch()

    report = refresh(tmp_path, demo=False, run_fetch=fake)

    assert report.prices_status == "import_failed"
    assert [(name, error) for name, error, _ in report.failures] == [
        ("bad.pdf", "UnsupportedDocumentError")
    ]
    assert fake.calls == []
    assert snapshot(tmp_path) == before


def stored_buy() -> Event:
    return Event(
        event_id="b1",
        type=EventType.BUY,
        date=date(2024, 1, 2),
        isin="USEXAMPLE049",
        name="Stored Inc.",
        qty=Decimal("1"),
        price=Decimal("100"),
        gross_amount=Decimal("100"),
        fee=Decimal("0"),
        net_amount=Decimal("100"),
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )


def test_an_empty_folder_does_not_fetch(tmp_path: Path) -> None:
    fake = FakeFetch()

    report = refresh(tmp_path, demo=False, run_fetch=fake)

    assert (report.files, report.added) == (0, 0)
    assert report.prices_status == "no_events"
    assert fake.calls == []
    assert list(tmp_path.iterdir()) == []


def test_demo_mode_changes_nothing_and_does_not_fetch(tmp_path: Path) -> None:
    data_dir = tmp_path / "demo"
    shutil.copytree(DEMO, data_dir)
    before = snapshot(data_dir)
    fake = FakeFetch()

    report = refresh(data_dir, demo=True, run_fetch=fake)

    assert report.prices_status == "disabled"
    assert (report.securities_added, report.securities_without_ticker) == (0, None)
    assert fake.calls == []
    assert snapshot(data_dir) == before


def test_a_ledger_error_is_reported_and_the_fetch_still_runs(tmp_path: Path) -> None:
    # The ledger takes EUR trades only.
    write_events(tmp_path / "events.csv", [stored_buy().model_copy(update={"currency": "USD"})])
    fake = FakeFetch()

    report = refresh(tmp_path, demo=False, run_fetch=fake)

    assert report.securities_error
    assert report.securities_without_ticker is None
    assert not (tmp_path / "securities.csv").exists()
    assert fake.calls == [tmp_path]
    assert report.prices_status == "fetched"


def test_a_fetch_error_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    add_pdfs(tmp_path, monkeypatch, {"buy": read_fixture("kauf_whole")})

    report = refresh(tmp_path, demo=False, run_fetch=FakeFetch(FetchResult(error="no")))

    assert report.added == 1
    assert (report.prices_status, report.prices_error) == ("error", "no")


def test_a_conflicting_stored_trade_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_pdfs(tmp_path, monkeypatch, {"buy": read_fixture("kauf_whole")})
    refresh(tmp_path, demo=True)
    (stored,) = read_events(tmp_path / "events.csv")
    write_events(tmp_path / "events.csv", [stored.model_copy(update={"name": "Another Name"})])
    fake = FakeFetch()

    with pytest.raises(StoreConflictError):
        refresh(tmp_path, demo=False, run_fetch=fake)

    assert fake.calls == []


def fake_run(monkeypatch: pytest.MonkeyPatch, stdout: str) -> list[tuple[list[str], dict]]:
    calls: list[tuple[list[str], dict]] = []

    def run(command: list[str], **kwargs: object) -> SimpleNamespace:
        calls.append((command, kwargs))
        return SimpleNamespace(stdout=stdout, stderr="", returncode=0)

    monkeypatch.setattr(refresh_module.subprocess, "run", run)
    return calls


def test_the_child_process_command_and_its_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = '{"ok": 3, "failed": [["BBB.DE", "ConnectionError"]], "skipped_without_ticker": 1}'
    calls = fake_run(monkeypatch, f"a warning\n{line}\n\n")

    result = refresh_module._run_fetch(tmp_path)

    assert result == FetchResult(ok=3, failed=["BBB.DE"])
    ((command, kwargs),) = calls
    assert command == [
        sys.executable,
        "-m",
        "gibbon_finance.market.fetch",
        str(tmp_path / "securities.csv"),
        str(tmp_path / "events.csv"),
        str(tmp_path / "adjustments.csv"),
        str(tmp_path / "benchmarks.csv"),
        str(tmp_path / "market"),
        "--json",
    ]
    assert kwargs == {"capture_output": True, "text": True, "timeout": 600}


@pytest.mark.parametrize(
    ("stdout", "error"),
    [
        ('a warning\n{"error": "Unexpected header"}\n', "Unexpected header"),
        ("Traceback (most recent call last):\n", FETCH_FAILED),
        ("", FETCH_FAILED),
        ("[1, 2]\n", FETCH_FAILED),
        ('{"ok": 1}\n', FETCH_FAILED),
    ],
)
def test_an_output_without_a_result_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stdout: str, error: str
) -> None:
    fake_run(monkeypatch, stdout)

    assert refresh_module._run_fetch(tmp_path) == FetchResult(error=error)


def test_a_timeout_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def run(command: list[str], **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(command, 600)

    monkeypatch.setattr(refresh_module.subprocess, "run", run)

    assert refresh_module._run_fetch(tmp_path) == FetchResult(error=FETCH_FAILED)
