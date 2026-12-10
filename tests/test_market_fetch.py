import json
import subprocess
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from builders import ISIN

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.market import yahoo
from gibbon_finance.market.cache import (
    PricePoint,
    TickerData,
    read_dividends,
    read_prices,
    write_ticker,
)
from gibbon_finance.market.fetch import FetchError, main, run
from gibbon_finance.market.securities import Security, write_securities
from gibbon_finance.store import write_events

OTHER = "US5949181045"
THIRD = "US88160R1014"
TODAY = date(2026, 11, 6)


def buy(event_id: str, isin: str, day: date) -> Event:
    return Event(
        event_id=event_id,
        type=EventType.BUY,
        date=day,
        isin=isin,
        name="Secret Name Inc.",
        qty=Decimal("7.5"),
        price=Decimal("100"),
        gross_amount=Decimal("750"),
        fee=Decimal("0"),
        net_amount=Decimal("750"),
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )


def ticker_data(close: str = "100", currency: str = "EUR") -> TickerData:
    return TickerData(prices=[PricePoint(date(2024, 1, 2), Decimal(close), currency)], dividends=[])


class FakeFetcher:
    def __init__(self, failing: set[str] | None = None, currency: str = "EUR") -> None:
        self.calls: list[tuple[object, ...]] = []
        self.failing = failing or set()
        self.currency = currency

    def __call__(self, ticker: str, start: date, end: date) -> TickerData:
        self.calls.append((ticker, start, end))
        if ticker in self.failing:
            raise ConnectionError("secret detail")
        return ticker_data(currency=self.currency)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("gibbon_finance.market.fetch.PAUSE_SECONDS", 0)


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path, Path]:
    securities = tmp_path / "securities.csv"
    events = tmp_path / "events.csv"
    write_events(
        events,
        [
            buy("b2", ISIN, date(2023, 5, 9)),
            buy("b1", OTHER, date(2021, 3, 1)),
            buy("b3", THIRD, date(2022, 1, 5)),
        ],
    )
    write_securities(
        securities,
        [
            Security(isin=ISIN, ticker="AAA.DE"),
            Security(isin=OTHER, ticker="BBB.DE"),
            Security(isin=THIRD),
        ],
    )
    return securities, events, tmp_path / "market"


def main_args(securities: Path, events: Path, cache: Path) -> list[str]:
    folder = cache.parent
    return [
        str(securities),
        str(events),
        str(folder / "adjustments.csv"),
        str(folder / "benchmarks.csv"),
        str(cache),
    ]


def test_only_ticker_and_dates_reach_the_fetcher(paths: tuple[Path, Path, Path]) -> None:
    securities, events, cache = paths
    fetcher = FakeFetcher()

    report = run(securities, events, cache, fetcher, today=TODAY)

    # The start is the earliest event date; the end is exclusive, so tomorrow.
    assert fetcher.calls == [
        ("AAA.DE", date(2021, 3, 1), date(2026, 11, 7)),
        ("BBB.DE", date(2021, 3, 1), date(2026, 11, 7)),
    ]
    assert report.ok == 2
    assert report.skipped_without_ticker == 1
    assert report.failed == []
    assert read_prices(cache, "AAA.DE") == ticker_data().prices


def test_a_failed_ticker_keeps_its_old_cache_and_the_run_goes_on(
    paths: tuple[Path, Path, Path],
) -> None:
    securities, events, cache = paths
    write_ticker(cache, "AAA.DE", ticker_data(close="55"))
    fetcher = FakeFetcher(failing={"AAA.DE"})

    report = run(securities, events, cache, fetcher, today=TODAY)

    assert report.ok == 1
    assert report.failed == [("AAA.DE", "ConnectionError")]
    assert read_prices(cache, "AAA.DE") == ticker_data(close="55").prices
    assert read_prices(cache, "BBB.DE") == ticker_data().prices


def test_a_ticker_without_prices_counts_as_failed(paths: tuple[Path, Path, Path]) -> None:
    securities, events, cache = paths

    def empty(ticker: str, start: date, end: date) -> TickerData:
        return TickerData(prices=[], dividends=[])

    report = run(securities, events, cache, empty, today=TODAY)

    assert report.ok == 0
    assert [reason for _, reason in report.failed] == ["FetchError: no prices"] * 2
    assert not cache.exists()


def test_a_non_eur_currency_is_stored_as_is(paths: tuple[Path, Path, Path]) -> None:
    securities, events, cache = paths

    run(securities, events, cache, FakeFetcher(currency="USD"), today=TODAY)

    assert read_prices(cache, "AAA.DE")[0].currency == "USD"
    assert read_dividends(cache, "AAA.DE") == []


def test_a_ticker_shared_by_two_isins_is_fetched_once(tmp_path: Path) -> None:
    write_events(tmp_path / "events.csv", [buy("b1", ISIN, date(2024, 1, 2))])
    write_securities(
        tmp_path / "securities.csv",
        [Security(isin=ISIN, ticker="AAA.DE"), Security(isin=OTHER, ticker="AAA.DE")],
    )
    fetcher = FakeFetcher()

    run(
        tmp_path / "securities.csv",
        tmp_path / "events.csv",
        tmp_path / "market",
        fetcher,
        today=TODAY,
    )

    assert len(fetcher.calls) == 1


def test_no_events_is_an_error(tmp_path: Path) -> None:
    write_securities(tmp_path / "securities.csv", [Security(isin=ISIN, ticker="AAA.DE")])

    with pytest.raises(FetchError, match="no events"):
        run(tmp_path / "securities.csv", tmp_path / "events.csv", tmp_path / "m", FakeFetcher())


def test_main_prints_counts_only_and_exits_zero(
    paths: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    securities, events, cache = paths

    code = main(
        main_args(securities, events, cache),
        fetcher=FakeFetcher(),
    )
    out = capsys.readouterr().out

    assert code == 0
    assert out.splitlines() == ["tickers: 2 ok, 0 failed; skipped: 1 without ticker"]


def test_main_exits_one_when_a_ticker_fails_and_names_it_only_with_verbose(
    paths: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    securities, events, cache = paths
    args = main_args(securities, events, cache)

    code = main(args, fetcher=FakeFetcher(failing={"BBB.DE"}))
    quiet = capsys.readouterr().out
    main([*args, "--verbose"], fetcher=FakeFetcher(failing={"BBB.DE"}))
    verbose = capsys.readouterr().out

    assert code == 1
    assert quiet.splitlines() == ["tickers: 1 ok, 1 failed; skipped: 1 without ticker"]
    assert "BBB.DE" not in quiet
    assert "  BBB.DE ConnectionError" in verbose
    assert "secret detail" not in verbose


def test_main_with_json_prints_one_line(
    paths: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    code = main([*main_args(*paths), "--json"], fetcher=FakeFetcher())
    lines = capsys.readouterr().out.splitlines()

    assert code == 0
    assert len(lines) == 1
    assert json.loads(lines[0]) == {"ok": 2, "skipped_without_ticker": 1, "failed": []}


def test_main_with_json_names_a_failed_ticker_and_exits_one(
    paths: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    code = main([*main_args(*paths), "--json"], fetcher=FakeFetcher(failing={"BBB.DE"}))
    out = capsys.readouterr().out

    assert code == 1
    assert json.loads(out) == {
        "ok": 1,
        "skipped_without_ticker": 1,
        "failed": [["BBB.DE", "ConnectionError"]],
    }
    assert "secret detail" not in out


def test_main_with_json_and_no_events_prints_an_error_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = main_args(tmp_path / "securities.csv", tmp_path / "events.csv", tmp_path / "m")

    code = main([*args, "--json"], fetcher=FakeFetcher())
    captured = capsys.readouterr()

    assert code == 2
    assert json.loads(captured.out) == {"error": "no events: run just import first"}
    assert captured.err == ""


def test_main_with_a_broken_map_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_events(tmp_path / "events.csv", [buy("b1", ISIN, date(2024, 1, 2))])
    (tmp_path / "securities.csv").write_text("wrong,header\n", encoding="utf-8")

    code = main(
        [
            str(tmp_path / "securities.csv"),
            str(tmp_path / "events.csv"),
            str(tmp_path / "adjustments.csv"),
            str(tmp_path / "benchmarks.csv"),
            str(tmp_path / "m"),
        ],
        fetcher=FakeFetcher(),
    )

    assert code == 2
    assert "Unexpected header" in capsys.readouterr().err


def test_main_with_a_broken_benchmarks_file_exits_two(
    paths: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    securities, events, cache = paths
    benchmarks = cache.parent / "benchmarks.csv"
    benchmarks.write_text("wrong,header\n", encoding="utf-8")

    code = main(main_args(securities, events, cache), fetcher=FakeFetcher())

    assert code == 2
    assert "Unexpected header" in capsys.readouterr().err


def test_main_with_the_wrong_number_of_arguments_exits_two(
    paths: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    securities, events, cache = paths

    code = main([str(securities), str(events), str(cache)], fetcher=FakeFetcher())

    assert code == 2
    assert "ADJUSTMENTS BENCHMARKS" in capsys.readouterr().err


def test_benchmark_tickers_are_fetched_with_the_holdings_tickers(
    paths: tuple[Path, Path, Path],
) -> None:
    securities, events, cache = paths
    benchmarks = cache.parent / "benchmarks.csv"
    benchmarks.write_text("ticker,label\nIDX.DE,World ETF\nBIG.DE,Big Stock\n", encoding="utf-8")
    fetcher = FakeFetcher()

    report = run(securities, events, cache, fetcher, today=TODAY, benchmarks_path=benchmarks)

    start, end = date(2021, 3, 1), date(2026, 11, 7)
    assert fetcher.calls == [
        ("AAA.DE", start, end),
        ("BBB.DE", start, end),
        ("BIG.DE", start, end),
        ("IDX.DE", start, end),
    ]
    assert report.ok == 4
    assert read_prices(cache, "IDX.DE") == ticker_data().prices


def write_opening_lot(path: Path, day: date) -> None:
    path.write_text(
        "kind,date,isin,new_isin,ratio,qty,cost,note\n"
        f"opening_lot,{day.isoformat()},{ISIN},,,3,300,test\n",
        encoding="utf-8",
    )


def test_an_opening_lot_before_the_first_event_moves_the_start_back(
    paths: tuple[Path, Path, Path],
) -> None:
    securities, events, cache = paths
    adjustments = cache.parent / "adjustments.csv"
    write_opening_lot(adjustments, date(2020, 12, 31))
    fetcher = FakeFetcher()

    run(securities, events, cache, fetcher, today=TODAY, adjustments_path=adjustments)

    assert {call[1] for call in fetcher.calls} == {date(2020, 12, 31)}


def test_an_opening_lot_after_the_first_event_changes_nothing(
    paths: tuple[Path, Path, Path],
) -> None:
    securities, events, cache = paths
    adjustments = cache.parent / "adjustments.csv"
    write_opening_lot(adjustments, date(2023, 1, 2))
    fetcher = FakeFetcher()

    run(securities, events, cache, fetcher, today=TODAY, adjustments_path=adjustments)

    assert {call[1] for call in fetcher.calls} == {date(2021, 3, 1)}


def test_a_ticker_in_the_map_and_the_benchmarks_is_fetched_once(
    paths: tuple[Path, Path, Path],
) -> None:
    securities, events, cache = paths
    benchmarks = cache.parent / "benchmarks.csv"
    benchmarks.write_text("ticker,label\nAAA.DE,Same as a holding\n", encoding="utf-8")
    fetcher = FakeFetcher()

    run(securities, events, cache, fetcher, today=TODAY, benchmarks_path=benchmarks)

    assert [call[0] for call in fetcher.calls] == ["AAA.DE", "BBB.DE"]


def test_a_missing_benchmarks_file_changes_nothing(paths: tuple[Path, Path, Path]) -> None:
    securities, events, cache = paths
    fetcher = FakeFetcher()

    run(
        securities,
        events,
        cache,
        fetcher,
        today=TODAY,
        benchmarks_path=cache.parent / "benchmarks.csv",
    )

    assert [call[0] for call in fetcher.calls] == ["AAA.DE", "BBB.DE"]


@pytest.mark.parametrize("flags", [[], ["--json"]])
def test_python_dash_m_reports_a_missing_extra_with_exit_two(
    tmp_path: Path, flags: list[str]
) -> None:
    # Run as `python -m`, the file is __main__. A FetchError raised from yahoo.py must still be
    # the class that main catches. The extra is hidden so the test does not depend on the env.
    code = (
        "import sys, runpy\n"
        "sys.modules['yfinance'] = None\n"
        "sys.argv = ['fetch', *sys.argv[1:]]\n"
        "runpy.run_module('gibbon_finance.market.fetch', run_name='__main__')\n"
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            code,
            str(tmp_path / "s.csv"),
            str(tmp_path / "e.csv"),
            str(tmp_path / "a.csv"),
            str(tmp_path / "b.csv"),
            "m",
            *flags,
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    message = json.loads(result.stdout)["error"] if flags else result.stderr
    assert "market extra is not installed" in message
    assert "Traceback" not in result.stderr


class FakeFrame:
    """Just enough of a pandas frame for fetch_ticker: no pandas needed."""

    empty = False

    def __init__(self, close: list[float], dividends: list[float]) -> None:
        days = [datetime(2024, 1, 2 + n) for n in range(len(close))]
        self.columns = {
            "Close": SimpleNamespace(items=lambda: list(zip(days, close, strict=True))),
            "Dividends": SimpleNamespace(items=lambda: list(zip(days, dividends, strict=True))),
        }

    def __getitem__(self, key: str) -> SimpleNamespace:
        return self.columns[key]


def test_values_that_round_to_zero_are_dropped_by_the_yahoo_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = FakeFrame(
        close=[100.123456, 0.00004, float("nan"), 7.5], dividends=[0.0, 3e-7, 0.25, 0.0]
    )
    fake = SimpleNamespace(
        Ticker=lambda ticker: SimpleNamespace(
            history=lambda **kwargs: frame, history_metadata={"currency": "EUR"}
        )
    )
    monkeypatch.setattr(yahoo, "_load", lambda: fake)

    data = yahoo.fetch_ticker("TST.DE", date(2024, 1, 1), date(2024, 2, 1))

    assert [p.close for p in data.prices] == [Decimal("100.1235"), Decimal("7.5000")]
    assert [d.amount for d in data.dividends] == [Decimal("0.250000")]
