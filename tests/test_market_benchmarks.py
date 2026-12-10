from pathlib import Path

import pytest

from gibbon_finance.market.benchmarks import Benchmark, BenchmarksError, read_benchmarks


def write(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "benchmarks.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_valid_file_in_file_order(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", "EUNL.DE,World ETF", "SAP.DE, SAP ")
    assert read_benchmarks(path) == [
        Benchmark(ticker="EUNL.DE", label="World ETF"),
        Benchmark(ticker="SAP.DE", label="SAP"),
    ]


def test_missing_file_is_no_benchmarks(tmp_path: Path) -> None:
    assert read_benchmarks(tmp_path / "benchmarks.csv") == []


def test_bad_header(tmp_path: Path) -> None:
    path = write(tmp_path, "symbol,label", "EUNL.DE,World ETF")
    with pytest.raises(BenchmarksError, match="Unexpected header"):
        read_benchmarks(path)


def test_bad_ticker_names_line_and_field_not_value(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", "EUNL.DE,World ETF", "bad ticker!,Other")
    with pytest.raises(BenchmarksError) as error:
        read_benchmarks(path)
    assert "Line 3" in str(error.value)
    assert "ticker" in str(error.value)
    assert "bad ticker!" not in str(error.value)


def test_empty_label_is_an_error(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", "EUNL.DE, ")
    with pytest.raises(BenchmarksError, match="Line 2: invalid value for label"):
        read_benchmarks(path)


def test_too_long_label_is_an_error(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", f"EUNL.DE,{'x' * 41}")
    with pytest.raises(BenchmarksError, match="Line 2: invalid value for label"):
        read_benchmarks(path)


def test_duplicate_ticker(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", "EUNL.DE,World ETF", "EUNL.DE,Again")
    with pytest.raises(BenchmarksError, match="Line 3: duplicate ticker"):
        read_benchmarks(path)


def test_five_rows_are_too_many(tmp_path: Path) -> None:
    rows = [f"T{number}.DE,Label {number}" for number in range(5)]
    path = write(tmp_path, "ticker,label", *rows)
    with pytest.raises(BenchmarksError, match="Line 6: more than 4"):
        read_benchmarks(path)


def test_four_rows_are_fine(tmp_path: Path) -> None:
    rows = [f"T{number}.DE,Label {number}" for number in range(4)]
    assert len(read_benchmarks(write(tmp_path, "ticker,label", *rows))) == 4


def test_short_row(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", "EUNL.DE")
    with pytest.raises(BenchmarksError, match="Line 2: too few cells"):
        read_benchmarks(path)


def test_long_row(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", "EUNL.DE,World ETF,extra")
    with pytest.raises(BenchmarksError, match="Line 2: too many cells"):
        read_benchmarks(path)


def test_a_file_that_is_not_utf_8_is_named_without_its_bytes(tmp_path: Path) -> None:
    path = tmp_path / "benchmarks.csv"
    path.write_bytes(b"ticker,label\nEUNL.DE," + "Müller".encode("cp1252") + b"\n")

    with pytest.raises(BenchmarksError) as error:
        read_benchmarks(path)

    assert str(error.value) == "benchmarks.csv: not UTF-8 text"


def test_a_field_over_the_csv_limit_is_a_benchmarks_error(tmp_path: Path) -> None:
    path = write(tmp_path, "ticker,label", "EUNL.DE," + "x" * 200_000)

    with pytest.raises(BenchmarksError) as error:
        read_benchmarks(path)

    assert str(error.value) == "benchmarks.csv: not valid CSV"


def test_a_folder_in_place_of_the_file_is_a_benchmarks_error(tmp_path: Path) -> None:
    (tmp_path / "benchmarks.csv").mkdir()

    with pytest.raises(BenchmarksError) as error:
        read_benchmarks(tmp_path / "benchmarks.csv")

    assert str(error.value) == "benchmarks.csv: cannot be read"
