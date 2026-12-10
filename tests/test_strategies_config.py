from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.market.securities import Security
from gibbon_finance.strategies.config import (
    StrategiesError,
    Strategy,
    check_members,
    member_problem,
    parse_strategies,
    read_strategies,
    write_strategies,
)

A = "XX0DEMOAAAA1"
B = "XX0DEMOBBBB2"
C = "XX0DEMOCCCC3"


def strategy(
    id: str = "core",
    name: str = "Core",
    band_pp: str = "5",
    members: tuple[tuple[str, str], ...] = ((A, "70"), (B, "30")),
) -> dict:
    return {
        "id": id,
        "name": name,
        "band_pp": band_pp,
        "members": [{"isin": isin, "target_pct": pct} for isin, pct in members],
    }


def parse(*strategies: dict) -> list[Strategy]:
    return parse_strategies({"version": 1, "strategies": list(strategies)})


def test_a_missing_file_means_no_strategies(tmp_path: Path) -> None:
    assert read_strategies(tmp_path / "strategies.json") == []


def test_a_round_trip_keeps_exact_decimals(tmp_path: Path) -> None:
    path = tmp_path / "strategies.json"
    written = parse(strategy(members=((A, "33.33"), (B, "33.33"), (C, "33.34")), band_pp="0.5"))

    write_strategies(path, written)

    assert read_strategies(path) == written
    assert '"target_pct": "33.34"' in path.read_text(encoding="utf-8")
    assert list(tmp_path.iterdir()) == [path]


def test_the_band_defaults_to_five() -> None:
    data = strategy()
    del data["band_pp"]

    assert parse(data)[0].band_pp == Decimal("5")


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (strategy(id="Not Allowed"), r"strategies\[0\]\.id"),
        (strategy(id="x" * 41), r"strategies\[0\]\.id"),
        (strategy(name=""), r"strategies\[0\]\.name"),
        (strategy(name="   "), r"strategies\[0\]\.name"),
        (strategy(name="x" * 41), r"strategies\[0\]\.name"),
        (strategy(band_pp="0.4"), r"strategies\[0\]\.band_pp"),
        (strategy(band_pp="50.1"), r"strategies\[0\]\.band_pp"),
        (strategy(band_pp="NaN"), r"strategies\[0\]\.band_pp"),
        (strategy(members=()), r"strategies\[0\]\.members"),
        (strategy(members=((A, "100"), (B, "0"))), r"members\[1\]\.target_pct"),
        (strategy(members=((A, "70"), (B, "29.99"))), "add up to exactly 100"),
        (strategy(members=(("nope", "100"),)), r"members\[0\]\.isin"),
        (strategy(members=((A, "50"), (A, "50"))), r"members\[1\]\.isin is already in a strategy"),
        ({**strategy(), "extra": 1}, r"strategies\[0\]\.extra"),
    ],
)
def test_each_rule_of_one_strategy(data: dict, message: str) -> None:
    with pytest.raises(StrategiesError, match=message):
        parse(data)


@pytest.mark.parametrize(
    ("second", "message"),
    [
        (strategy(name="Other", members=((C, "100"),)), r"strategies\[1\]\.id is used twice"),
        (
            strategy(id="other", name="CORE", members=((C, "100"),)),
            r"strategies\[1\]\.name is used twice",
        ),
        (
            strategy(id="other", name="Other", members=((B, "100"),)),
            r"strategies\[1\]\.members\[0\]\.isin is already in a strategy",
        ),
    ],
)
def test_ids_names_and_members_are_unique_across_strategies(second: dict, message: str) -> None:
    with pytest.raises(StrategiesError, match=message):
        parse(strategy(), second)


def test_at_most_twenty_strategies() -> None:
    many = [
        strategy(id=f"s{i}", name=f"S{i}", members=((f"XX0DEMO{i:04d}1", "100"),))
        for i in range(21)
    ]

    assert len(parse(*many[:20])) == 20
    with pytest.raises(StrategiesError, match="strategies"):
        parse(*many)


@pytest.mark.parametrize("content", [b"{", b"\xff\xfe", b'{"version": 2, "strategies": []}', b"[]"])
def test_a_broken_file_is_a_strategies_error(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "strategies.json"
    path.write_bytes(content)

    with pytest.raises(StrategiesError):
        read_strategies(path)


def test_errors_never_quote_a_value() -> None:
    secret = strategy(name="Secret name " * 5, members=((A, "12345"),))

    with pytest.raises(StrategiesError) as error:
        parse(secret)

    assert "Secret" not in str(error.value)
    assert "12345" not in str(error.value)
    assert A not in str(error.value)


def test_a_failed_write_leaves_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "strategies.json"
    write_strategies(path, parse(strategy()))
    before = path.read_bytes()

    def fail(*args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("gibbon_finance.core.files.os.replace", fail)
    with pytest.raises(OSError):
        write_strategies(path, parse(strategy(name="New")))

    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_write_checks_the_strategies_together(tmp_path: Path) -> None:
    path = tmp_path / "strategies.json"
    twice = parse(strategy()) * 2

    with pytest.raises(StrategiesError):
        write_strategies(path, twice)

    assert not path.exists()


def test_members_must_be_mapped_etfs_with_a_current_isin() -> None:
    securities = {
        A: Security(isin=A, asset_class="ETF"),
        B: Security(isin=B, asset_class="Stock"),
    }
    renamed = Adjustment(
        kind=AdjustmentKind.ISIN_CHANGE, date=date(2024, 1, 1), isin=A, new_isin=C, note="n"
    )
    strategies = parse(strategy(members=((A, "40"), (B, "30"), (C, "30"))))

    assert check_members(strategies, securities) == [
        "strategies[0].members[1]: its asset_class in securities.csv is not ETF",
        "strategies[0].members[2]: no row in securities.csv",
    ]
    assert check_members(strategies, securities, [renamed])[0] == (
        "strategies[0].members[0]: its ISIN has changed; pick the new one"
    )
    codes = [member_problem(isin, securities, [renamed]) for isin in (A, B, C)]
    assert codes == ["isin_changed", "not_etf", "no_securities_row"]
    assert member_problem(A, securities) is None
