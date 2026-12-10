"""What the Import button does: import the PDFs, add securities rows, fetch prices.

The price fetch is the only step that goes online. It runs as a child process, so the process that
calls this module never imports network code.
"""

import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from gibbon_finance.core.errors import ChecksumError
from gibbon_finance.importer import import_folder
from gibbon_finance.ledger.adjustments import AdjustmentsError
from gibbon_finance.ledger.fifo import LedgerError
from gibbon_finance.market.securities import SecuritiesError, add_open_positions
from gibbon_finance.store import read_events

FETCH_MODULE = "gibbon_finance.market.fetch"
FETCH_TIMEOUT_SECONDS = 600
# Shown instead of a traceback. The terminal command prints the details.
FETCH_FAILED = "The fetch failed. Run just fetch-market-verbose."

PricesStatus = Literal["fetched", "import_failed", "no_events", "disabled", "error"]


@dataclass
class FetchResult:
    ok: int = 0
    failed: list[str] = field(default_factory=list)  # tickers only, never the reasons
    error: str | None = None


@dataclass
class RefreshReport:
    files: int
    parsed: int
    failed: int
    added: int
    unchanged: int
    failures: list[tuple[str, str, str]]  # (file name, error class, message)
    prices_status: PricesStatus
    securities_added: int = 0
    securities_without_ticker: int | None = None  # None: the securities step gave no count
    securities_error: str | None = None
    prices_ok: int = 0
    prices_failed: list[str] = field(default_factory=list)
    prices_error: str | None = None


def refresh(
    data_dir: Path, demo: bool, run_fetch: Callable[[Path], FetchResult] | None = None
) -> RefreshReport:
    """Run the three steps on data_dir. StoreError and StoreConflictError propagate.

    A failed import stops the run, and so do demo mode and a store without events: none of them
    writes the securities map or goes online.
    """
    events_path = data_dir / "events.csv"
    imported = import_folder(data_dir / "raw", events_path)
    report = RefreshReport(**vars(imported), prices_status="import_failed")
    if imported.failed:
        return report
    if demo:
        report.prices_status = "disabled"
        return report
    if not read_events(events_path):
        report.prices_status = "no_events"
        return report

    try:
        added, _kept, without_ticker = add_open_positions(
            data_dir / "securities.csv", events_path, data_dir / "adjustments.csv"
        )
    except (SecuritiesError, AdjustmentsError, LedgerError, ChecksumError) as exc:
        # Reported, not fatal: the tickers already in the map can still be priced.
        report.securities_error = str(exc)
    else:
        report.securities_added = added
        report.securities_without_ticker = without_ticker

    # Looked up at call time, not as a default argument, so a test can replace _run_fetch.
    fetched = (run_fetch or _run_fetch)(data_dir)
    report.prices_status = "fetched" if fetched.error is None else "error"
    report.prices_ok = fetched.ok
    report.prices_failed = fetched.failed
    report.prices_error = fetched.error
    return report


def _run_fetch(data_dir: Path) -> FetchResult:
    names = ("securities.csv", "events.csv", "adjustments.csv", "benchmarks.csv", "market")
    paths = [str(data_dir / name) for name in names]
    command = [sys.executable, "-m", FETCH_MODULE, *paths, "--json"]
    try:
        # The output names tickers: it is read here and never logged.
        done = subprocess.run(
            command, capture_output=True, text=True, timeout=FETCH_TIMEOUT_SECONDS
        )
    except (subprocess.TimeoutExpired, OSError):
        return FetchResult(error=FETCH_FAILED)
    return _read_output(done.stdout)


def _read_output(stdout: str) -> FetchResult:
    """The result in the last non-empty line. The library may print warnings before it."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    try:
        data = json.loads(lines[-1])
        if "error" in data:
            return FetchResult(error=str(data["error"]))
        return FetchResult(ok=int(data["ok"]), failed=[ticker for ticker, _ in data["failed"]])
    except (IndexError, KeyError, TypeError, ValueError):
        return FetchResult(error=FETCH_FAILED)
