from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.exposure.config import (
    ExposureError,
    Fund,
    Share,
    parse_exposure,
    read_exposure,
    write_exposure,
)

ISIN = "XX0DEMOWRLD1"
OTHER = "XX0DEMOEMRG7"


def content(**changes: object) -> dict:
    fund = {
        "isin": ISIN,
        "as_of": "2026-09-30",
        "countries": [{"name": "United States", "pct": "60.5"}],
        "sectors": [{"name": "Financials", "pct": "20"}],
        **changes,
    }
    return {"version": 1, "funds": [fund]}


def shares(*items: tuple[str, str]) -> list[dict[str, str]]:
    return [{"name": name, "pct": pct} for name, pct in items]


def test_a_fund_is_read_with_exact_decimals() -> None:
    (fund,) = parse_exposure(content())
    assert fund.as_of == date(2026, 9, 30)
    assert fund.countries == [Share(name="United States", pct=Decimal("60.5"))]


def test_a_list_may_add_up_to_exactly_100_and_may_be_empty() -> None:
    full = shares(("A", "33.3"), ("B", "66.7"))
    (fund,) = parse_exposure(content(countries=full, sectors=[]))
    assert fund.sectors == []


@pytest.mark.parametrize(
    "changes",
    [
        {"countries": shares(("A", "60"), ("B", "40.01"))},
        {"countries": shares(("A", "0"))},
        {"countries": shares(("A", "-1"))},
        {"countries": shares(("A", "NaN"))},
        {"countries": shares(("", "1"))},
        {"countries": shares(("x" * 41, "1"))},
        {"countries": shares(("Japan", "1"), (" japan ", "1"))},
        {"sectors": shares(("Banks", "1"))},
        {"countries": shares((" no DATA ", "1"))},
        {"as_of": "soon"},
        {"isin": "nope"},
        {"extra": 1},
    ],
)
def test_a_broken_rule_is_refused(changes: dict) -> None:
    with pytest.raises(ExposureError):
        parse_exposure(content(**changes))


def test_an_isin_is_listed_once() -> None:
    data = content()
    data["funds"] *= 2
    with pytest.raises(ExposureError, match=r"funds\[1\].isin is listed twice"):
        parse_exposure(data)


def test_an_error_does_not_quote_the_file() -> None:
    with pytest.raises(ExposureError) as caught:
        parse_exposure(content(sectors=shares(("Secret Sector", "1"))))
    assert "Secret" not in str(caught.value)


def test_write_then_read_gives_the_same_funds(tmp_path: Path) -> None:
    funds = parse_exposure(content())
    path = tmp_path / "data" / "exposure.json"
    write_exposure(path, funds)
    assert read_exposure(path) == funds
    assert '"pct": "60.5"' in path.read_text()


def test_a_missing_file_is_no_data(tmp_path: Path) -> None:
    assert read_exposure(tmp_path / "exposure.json") == []


def test_a_file_that_is_not_json_is_refused(tmp_path: Path) -> None:
    (tmp_path / "exposure.json").write_text("{")
    with pytest.raises(ExposureError, match="Invalid JSON"):
        read_exposure(tmp_path / "exposure.json")


def test_a_refused_write_keeps_the_old_file(tmp_path: Path) -> None:
    path = tmp_path / "exposure.json"
    write_exposure(path, parse_exposure(content()))
    before = path.read_text()
    twice = [Fund(isin=OTHER, as_of=date(2026, 9, 30))] * 2
    with pytest.raises(ExposureError):
        write_exposure(path, twice)
    assert path.read_text() == before
    assert list(tmp_path.iterdir()) == [path]
