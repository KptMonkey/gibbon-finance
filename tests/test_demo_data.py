import subprocess
import sys
from datetime import date
from math import floor
from pathlib import Path

from gibbon_finance import dashboard
from gibbon_finance.goals.config import read_goal
from gibbon_finance.inputs import load_statements
from gibbon_finance.ledger.adjustments import read_adjustments
from gibbon_finance.ledger.fifo import build_ledger
from gibbon_finance.market.benchmarks import read_benchmarks
from gibbon_finance.market.cache import has_dividends, read_dividends, read_prices
from gibbon_finance.reconcile import run
from gibbon_finance.store import read_events

DEMO = Path(__file__).parent / "fixtures" / "demo"
STATEMENTS = DEMO / "raw" / "ing" / "auszug"
PICTURES = [f"{number:032x}.png" for number in (1, 2, 3)]
FIXED_FILES = {"benchmarks.csv", "goal.json", "strategies.json", "exposure.json", *PICTURES}
MAKE_DEMO_DATA = Path(__file__).parent.parent / "tools" / "make_demo_data.py"


def make_demo_data(out: Path) -> None:
    subprocess.run([sys.executable, str(MAKE_DEMO_DATA), str(out)], check=True, capture_output=True)


def test_demo_reconciles() -> None:
    report = run(DEMO / "events.csv", DEMO / "adjustments.csv", STATEMENTS)

    assert report.verdict == "passed"
    assert report.positions_matched > 0
    assert report.positions_mismatched == 0
    assert report.sells_uncovered == 0
    assert report.sells_no_ing_figure == 0


def test_demo_has_a_gain_and_a_loss() -> None:
    events = read_events(DEMO / "events.csv")
    adjustments = read_adjustments(DEMO / "adjustments.csv")
    newest = load_statements(STATEMENTS)[-1]
    ledger = build_ledger(events, adjustments, as_of=newest.date)

    results = [
        position.market_value - ledger.positions[position.isin].cost
        for position in newest.positions
        if position.market_value is not None
    ]
    assert any(result > 0 for result in results)
    assert any(result < 0 for result in results)
    assert any(disposal.gain < 0 for disposal in ledger.disposals)
    assert any(disposal.gain > 0 for disposal in ledger.disposals)


def test_demo_benchmarks_are_eur_and_cover_the_first_flow() -> None:
    benchmarks = read_benchmarks(DEMO / "benchmarks.csv")
    first_event = min(event.date for event in read_events(DEMO / "events.csv"))

    assert [item.ticker for item in benchmarks] == ["DEMIDX.DE", "DEMBIG.DE"]
    for item in benchmarks:
        prices = read_prices(DEMO / "market", item.ticker)
        assert prices[0].date <= first_event
        assert {price.currency for price in prices} == {"EUR"}
        assert has_dividends(DEMO / "market", item.ticker)
    assert read_dividends(DEMO / "market", "DEMIDX.DE")
    assert read_dividends(DEMO / "market", "DEMBIG.DE") == []


def test_demo_data_is_repeatable(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"

    make_demo_data(first)
    make_demo_data(second)

    files = sorted(path.relative_to(first) for path in first.rglob("*") if path.is_file())
    assert files == sorted(path.relative_to(second) for path in second.rglob("*") if path.is_file())
    for name in files:
        assert (first / name).read_bytes() == (second / name).read_bytes()
    # The checked-in benchmark files are what the generator writes now.
    for name in files:
        if "DEMIDX" in name.name or "DEMBIG" in name.name or name.name in FIXED_FILES:
            assert (first / name).read_bytes() == (DEMO / name).read_bytes()


def test_demo_goal_shows_the_picture_of_its_value_and_has_a_band() -> None:
    goal = read_goal(DEMO / "goal.json")
    result = dashboard.load(DEMO, today=date(2026, 11, 6))

    assert goal is not None
    assert goal.images == PICTURES
    assert all((DEMO / "goal-images" / name).is_file() for name in PICTURES)
    assert result.summary is not None and result.goal is not None
    steps = result.summary.market_value * 2 / goal.target
    assert result.goal.image_index == min(max(floor(steps), 0), 2)
    assert result.performance is not None
    full_years = [
        item
        for item in result.performance.without_dividends.per_year
        if not item.partial and item.twr_pct is not None
    ]
    assert len(full_years) >= 2


def test_demo_strategies_show_a_drifted_one_and_a_single_member_one() -> None:
    result = dashboard.load(DEMO, today=date(2026, 11, 6))

    assert result.strategies_error is None
    core, safety = result.strategies
    assert (core.strategy.name, core.status.needs_rebalancing) == ("Core", True)
    assert core.to_band is not None and core.exact is not None
    assert 0 < core.to_band < core.exact
    assert (safety.strategy.name, safety.status.needs_rebalancing) == ("Safety", False)
    assert safety.to_band == 0
