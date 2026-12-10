from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.market import cache
from gibbon_finance.market.cache import (
    CacheError,
    DividendPoint,
    PricePoint,
    TickerData,
    has_dividends,
    read_dividends,
    read_prices,
    write_ticker,
)

TICKER = "EUNL.DE"


def data() -> TickerData:
    return TickerData(
        prices=[
            PricePoint(date(2024, 1, 3), Decimal("101.2500"), "EUR"),
            PricePoint(date(2024, 1, 2), Decimal("100"), "EUR"),
        ],
        dividends=[DividendPoint(date(2024, 1, 3), Decimal("0.242298"), "EUR")],
    )


def test_round_trip_sorted_with_exact_decimal_strings(tmp_path: Path) -> None:
    write_ticker(tmp_path, TICKER, data())

    assert read_prices(tmp_path, TICKER) == [
        PricePoint(date(2024, 1, 2), Decimal("100"), "EUR"),
        PricePoint(date(2024, 1, 3), Decimal("101.2500"), "EUR"),
    ]
    assert read_dividends(tmp_path, TICKER) == data().dividends
    lines = (tmp_path / "prices" / f"{TICKER}.csv").read_text(encoding="utf-8").splitlines()
    assert lines == ["date,close,currency", "2024-01-02,100,EUR", "2024-01-03,101.2500,EUR"]


def test_missing_files_read_as_empty(tmp_path: Path) -> None:
    assert read_prices(tmp_path, "NOPE") == []
    assert read_dividends(tmp_path, "NOPE") == []


def test_no_dividends_still_writes_a_readable_file(tmp_path: Path) -> None:
    write_ticker(tmp_path, TICKER, TickerData(prices=data().prices, dividends=[]))

    assert read_dividends(tmp_path, TICKER) == []
    assert (tmp_path / "dividends" / f"{TICKER}.csv").exists()
    assert has_dividends(tmp_path, TICKER)
    assert not has_dividends(tmp_path, "NOPE")


def test_a_non_eur_currency_is_stored_as_is(tmp_path: Path) -> None:
    usd = TickerData(prices=[PricePoint(date(2024, 1, 2), Decimal("190.5"), "USD")], dividends=[])

    write_ticker(tmp_path, "AAPL", usd)

    assert read_prices(tmp_path, "AAPL")[0].currency == "USD"


def test_rewrite_replaces_the_file_and_leaves_no_temp_files(tmp_path: Path) -> None:
    write_ticker(tmp_path, TICKER, data())
    write_ticker(tmp_path, TICKER, TickerData(prices=data().prices[:1], dividends=[]))

    assert len(read_prices(tmp_path, TICKER)) == 1
    names = sorted(p.name for p in tmp_path.rglob("*") if p.is_file())
    assert names == [f"{TICKER}.csv", f"{TICKER}.csv"]


def test_bad_header_raises(tmp_path: Path) -> None:
    (tmp_path / "prices").mkdir()
    (tmp_path / "prices" / f"{TICKER}.csv").write_text("wrong,header\n", encoding="utf-8")

    with pytest.raises(CacheError, match="unexpected header"):
        read_prices(tmp_path, TICKER)


@pytest.mark.parametrize(
    ("row", "column"),
    [
        ("nope,100,EUR", "date"),
        ("2024-01-02,12abc,EUR", "close"),
        ("2024-01-02,-5,EUR", "close"),
        ("2024-01-02,100,EURO", "currency"),
    ],
)
def test_bad_value_names_line_and_column_not_the_value(
    tmp_path: Path, row: str, column: str
) -> None:
    (tmp_path / "prices").mkdir()
    path = tmp_path / "prices" / f"{TICKER}.csv"
    path.write_text(f"date,close,currency\n{row}\n", encoding="utf-8")

    with pytest.raises(CacheError) as caught:
        read_prices(tmp_path, TICKER)

    assert f"line 2: invalid {column}" in str(caught.value)
    assert "12abc" not in str(caught.value)


def test_a_failure_while_writing_the_second_file_keeps_both_old_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_ticker(tmp_path, TICKER, data())
    old_prices = read_prices(tmp_path, TICKER)
    old_dividends = read_dividends(tmp_path, TICKER)
    real_stage = cache._stage
    calls = []

    def failing_stage(path: Path, columns: list[str], rows: list) -> str:
        calls.append(path.parent.name)
        if len(calls) == 2:
            raise OSError("disk full")
        return real_stage(path, columns, rows)

    monkeypatch.setattr(cache, "_stage", failing_stage)
    new = TickerData(prices=[PricePoint(date(2025, 1, 2), Decimal("5"), "EUR")], dividends=[])

    with pytest.raises(OSError):
        write_ticker(tmp_path, TICKER, new)

    assert read_prices(tmp_path, TICKER) == old_prices
    assert read_dividends(tmp_path, TICKER) == old_dividends
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == [f"{TICKER}.csv"] * 2


def test_a_short_row_is_a_cache_error_not_a_crash(tmp_path: Path) -> None:
    (tmp_path / "prices").mkdir()
    path = tmp_path / "prices" / f"{TICKER}.csv"
    path.write_text("date,close,currency\n2024-01-02,100\n", encoding="utf-8")

    with pytest.raises(CacheError, match="line 2: too few cells"):
        read_prices(tmp_path, TICKER)


def test_a_cache_file_that_is_not_utf_8_is_named_without_its_bytes(tmp_path: Path) -> None:
    (tmp_path / "prices").mkdir()
    (tmp_path / "prices" / f"{TICKER}.csv").write_bytes(
        b"date,close,currency\n2024-01-02," + "Müller".encode("cp1252") + b"\n"
    )

    with pytest.raises(CacheError) as error:
        read_prices(tmp_path, TICKER)

    assert str(error.value) == f"{TICKER}.csv: not UTF-8 text"


def test_a_field_over_the_csv_limit_is_a_cache_error(tmp_path: Path) -> None:
    (tmp_path / "prices").mkdir()
    (tmp_path / "prices" / f"{TICKER}.csv").write_text(
        "date,close,currency\n2024-01-02," + "9" * 200_000 + ",EUR\n", encoding="utf-8"
    )

    with pytest.raises(CacheError) as error:
        read_prices(tmp_path, TICKER)

    assert str(error.value) == f"{TICKER}.csv: not valid CSV"


def test_a_folder_in_place_of_a_cache_file_is_a_cache_error(tmp_path: Path) -> None:
    (tmp_path / "prices" / f"{TICKER}.csv").mkdir(parents=True)

    with pytest.raises(CacheError) as error:
        read_prices(tmp_path, TICKER)

    assert str(error.value) == f"{TICKER}.csv: cannot be read"
