"""The market cache: one CSV per ticker for prices and one for dividends.

Layout under the cache directory:
    prices/<ticker>.csv      date,close,currency
    dividends/<ticker>.csv   ex_date,amount,currency
Values are Decimal strings. A missing file reads as an empty list. Only `fetch` writes here.
"""

import csv
import io
import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from gibbon_finance.core.files import stage

PRICE_COLUMNS = ["date", "close", "currency"]
DIVIDEND_COLUMNS = ["ex_date", "amount", "currency"]


@dataclass(frozen=True)
class PricePoint:
    date: date
    close: Decimal
    currency: str


@dataclass(frozen=True)
class DividendPoint:
    ex_date: date
    amount: Decimal
    currency: str


@dataclass(frozen=True)
class TickerData:
    prices: list[PricePoint]
    dividends: list[DividendPoint]


class CacheError(Exception):
    """A cache file is invalid. Names the file, line and column, never the value."""


class FetchError(Exception):
    """A ticker could not be fetched, or there is nothing to fetch for. It lives here, not in
    `fetch`, because `python -m gibbon_finance.market.fetch` runs that file as `__main__` and a
    second import of it would make a second class that `except FetchError` does not catch."""


def read_prices(cache_dir: Path, ticker: str) -> list[PricePoint]:
    rows = _read(_path(cache_dir, "prices", ticker), PRICE_COLUMNS)
    return [PricePoint(day, close, currency) for day, close, currency in rows]


def read_dividends(cache_dir: Path, ticker: str) -> list[DividendPoint]:
    rows = _read(_path(cache_dir, "dividends", ticker), DIVIDEND_COLUMNS)
    return [DividendPoint(day, amount, currency) for day, amount, currency in rows]


def has_dividends(cache_dir: Path, ticker: str) -> bool:
    """Whether the dividends of the ticker were fetched. An empty file means none were paid."""
    return _path(cache_dir, "dividends", ticker).exists()


def write_ticker(cache_dir: Path, ticker: str, data: TickerData) -> None:
    """Replace both files of a ticker, sorted by date. Both are written to temp files first, so
    a failure while writing leaves the old files untouched; only then are they renamed."""
    prices = [(p.date, p.close, p.currency) for p in sorted(data.prices, key=lambda p: p.date)]
    dividends = [
        (d.ex_date, d.amount, d.currency) for d in sorted(data.dividends, key=lambda d: d.ex_date)
    ]
    staged: list[tuple[Path, Path]] = []
    try:
        for path, columns, rows in (
            (_path(cache_dir, "prices", ticker), PRICE_COLUMNS, prices),
            (_path(cache_dir, "dividends", ticker), DIVIDEND_COLUMNS, dividends),
        ):
            staged.append((_stage(path, columns, rows), path))
        for tmp, path in staged:
            os.replace(tmp, path)
    except Exception:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)
        raise


def _path(cache_dir: Path, kind: str, ticker: str) -> Path:
    return Path(cache_dir) / kind / f"{ticker}.csv"


def _read(path: Path, columns: list[str]) -> list[tuple[date, Decimal, str]]:
    if not path.exists():
        return []
    rows = []
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        # The message of this error would quote bytes of the file.
        raise CacheError(f"{path.name}: not UTF-8 text") from None
    except OSError:
        raise CacheError(f"{path.name}: cannot be read") from None
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        fieldnames = reader.fieldnames
        table = list(reader)
    except csv.Error:
        raise CacheError(f"{path.name}: not valid CSV") from None
    if fieldnames != columns:
        raise CacheError(f"{path.name}: unexpected header")
    for line_number, row in enumerate(table, start=2):
        if None in row:
            raise CacheError(f"{path.name} line {line_number}: too many cells")
        if None in row.values():
            raise CacheError(f"{path.name} line {line_number}: too few cells")
        try:
            day = date.fromisoformat(row[columns[0]])
        except ValueError:
            raise CacheError(f"{path.name} line {line_number}: invalid {columns[0]}") from None
        try:
            value = Decimal(row[columns[1]])
        except InvalidOperation:
            raise CacheError(f"{path.name} line {line_number}: invalid {columns[1]}") from None
        if not value.is_finite() or value <= 0:
            raise CacheError(f"{path.name} line {line_number}: invalid {columns[1]}")
        if len(row["currency"]) != 3:
            raise CacheError(f"{path.name} line {line_number}: invalid currency")
        rows.append((day, value, row["currency"]))
    return rows


def _stage(path: Path, columns: list[str], rows: list[tuple[date, Decimal, str]]) -> Path:
    """Write the rows to a temp file next to `path` and return it."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for day, value, currency in rows:
        writer.writerow([day.isoformat(), str(value), currency])
    return stage(path, buffer.getvalue())
