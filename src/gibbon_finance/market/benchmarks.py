"""The benchmark list: the tickers the user's cash flows are simulated into.

The user keeps it by hand in data/benchmarks.csv. Its tickers are fetched like those of the
holdings (the ticker only, never an ISIN, name, quantity or amount).
"""

import csv
import io
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from gibbon_finance.core.errors import invalid_fields
from gibbon_finance.market.securities import TICKER_PATTERN

COLUMNS = ["ticker", "label"]
MAX_BENCHMARKS = 4


class Benchmark(BaseModel):
    """One row of the list: a ticker and the name the dashboard shows for it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ticker: str = Field(pattern=TICKER_PATTERN)
    label: str = Field(min_length=1, max_length=40)


class BenchmarksError(Exception):
    """A benchmarks row is invalid. Names the line number and the field, never the value."""


def read_benchmarks(path: Path) -> list[Benchmark]:
    """Read the list in file order. A missing file means no benchmarks, not an error."""
    path = Path(path)
    if not path.exists():
        return []
    benchmarks: list[Benchmark] = []
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        # The message of this error would quote bytes of the file.
        raise BenchmarksError(f"{path.name}: not UTF-8 text") from None
    except OSError:
        raise BenchmarksError(f"{path.name}: cannot be read") from None
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        fieldnames = reader.fieldnames
        rows = list(reader)
    except csv.Error:
        raise BenchmarksError(f"{path.name}: not valid CSV") from None
    if fieldnames != COLUMNS:
        raise BenchmarksError("Unexpected header")
    for line_number, row in enumerate(rows, start=2):
        if None in row:
            raise BenchmarksError(f"Line {line_number}: too many cells")
        if None in row.values():
            raise BenchmarksError(f"Line {line_number}: too few cells")
        data = {key: value.strip() for key, value in row.items()}
        try:
            benchmark = Benchmark(**data)
        except ValidationError as exc:
            raise BenchmarksError(
                f"Line {line_number}: invalid value for {invalid_fields(exc)}"
            ) from None
        if any(item.ticker == benchmark.ticker for item in benchmarks):
            raise BenchmarksError(f"Line {line_number}: duplicate ticker")
        if len(benchmarks) == MAX_BENCHMARKS:
            raise BenchmarksError(f"Line {line_number}: more than {MAX_BENCHMARKS} benchmarks")
        benchmarks.append(benchmark)
    return benchmarks
