"""The fetch command: the only place that asks the network for prices and dividends.

Run by the user as `just fetch-market`, or by the Import button as a child process. Only
(ticker, start, end) leaves the machine. The API server never imports this module. A failed ticker
keeps its old cache and the run goes on.
"""

import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

from gibbon_finance.core.errors import ChecksumError
from gibbon_finance.ledger.adjustments import AdjustmentKind, AdjustmentsError, read_adjustments
from gibbon_finance.market.benchmarks import BenchmarksError, read_benchmarks
from gibbon_finance.market.cache import CacheError, FetchError, TickerData, write_ticker
from gibbon_finance.market.securities import SecuritiesError, read_securities
from gibbon_finance.store import StoreError, read_events

Fetcher = Callable[[str, date, date], TickerData]

# A pause between tickers keeps the run polite towards a service that rate-limits.
PAUSE_SECONDS = 1.0


@dataclass
class FetchReport:
    ok: int = 0
    skipped_without_ticker: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)  # (ticker, reason)


def run(
    securities_path: Path,
    events_path: Path,
    cache_dir: Path,
    fetcher: Fetcher,
    today: date | None = None,
    benchmarks_path: Path | None = None,
    adjustments_path: Path | None = None,
) -> FetchReport:
    """Fetch every ticker in the map and in the benchmark list from the first cash flow up to
    today: the first event, or an earlier opening lot. A ticker in both is fetched once."""
    events = read_events(events_path)
    if not events:
        raise FetchError("no events: run just import first")
    days = [event.date for event in events]
    if adjustments_path is not None:
        days += [
            item.date
            for item in read_adjustments(adjustments_path)
            if item.kind == AdjustmentKind.OPENING_LOT
        ]
    start = min(days)
    end = (today or date.today()) + timedelta(days=1)  # the end is exclusive

    securities = read_securities(securities_path)
    report = FetchReport()
    report.skipped_without_ticker = sum(1 for s in securities.values() if s.ticker is None)
    wanted = {s.ticker for s in securities.values() if s.ticker is not None}
    if benchmarks_path is not None:
        wanted |= {item.ticker for item in read_benchmarks(benchmarks_path)}
    tickers = sorted(wanted)

    for index, ticker in enumerate(tickers):
        if index:
            time.sleep(PAUSE_SECONDS)
        try:
            data = fetcher(ticker, start, end)
            if not data.prices:
                raise FetchError("no prices")
            write_ticker(cache_dir, ticker, data)
        except Exception as exc:  # one bad ticker must not stop the others
            report.failed.append((ticker, type(exc).__name__ + _detail(exc)))
        else:
            report.ok += 1
    return report


def _detail(exc: Exception) -> str:
    return f": {exc}" if isinstance(exc, FetchError) else ""


def main(argv: list[str] | None = None, fetcher: Fetcher | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    verbose = "--verbose" in args
    as_json = "--json" in args
    positional = [arg for arg in args if arg not in ("--verbose", "--json")]

    def refuse(message: str) -> int:
        if as_json:
            print(json.dumps({"error": message}))
        else:
            print(message, file=sys.stderr)
        return 2

    if len(positional) != 5:
        usage = "usage: python -m gibbon_finance.market.fetch"
        names = "SECURITIES EVENTS ADJUSTMENTS BENCHMARKS CACHE_DIR"
        return refuse(f"{usage} {names} [--verbose] [--json]")

    if fetcher is None:
        from gibbon_finance.market import yahoo

        try:
            yahoo.ensure_installed()
        except FetchError as exc:
            return refuse(str(exc))
        fetcher = yahoo.fetch_ticker

    try:
        report = run(
            Path(positional[0]),
            Path(positional[1]),
            Path(positional[4]),
            fetcher,
            benchmarks_path=Path(positional[3]),
            adjustments_path=Path(positional[2]),
        )
    except (
        FetchError,
        SecuritiesError,
        BenchmarksError,
        AdjustmentsError,
        StoreError,
        CacheError,
        ChecksumError,
    ) as exc:
        return refuse(str(exc))

    if as_json:
        print(json.dumps(asdict(report)))
    else:
        print(
            f"tickers: {report.ok} ok, {len(report.failed)} failed; "
            f"skipped: {report.skipped_without_ticker} without ticker"
        )
        if verbose:
            for ticker, reason in report.failed:
                print(f"  {ticker} {reason}")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
