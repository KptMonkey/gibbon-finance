import os
import shutil
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from builders import ISIN

from gibbon_finance import dashboard
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.goals.config import Goal, GoalError, read_goal, write_goal
from gibbon_finance.goals.images import save_image
from gibbon_finance.market.cache import CacheError, PricePoint, TickerData, write_ticker
from gibbon_finance.store import write_events
from gibbon_finance.strategies.config import StrategiesError, parse_strategies

DEMO = Path(__file__).parent / "fixtures" / "demo"
BROKEN_GOAL = '{"version": 1, "target": "0"}'
LEFTOVER = "data/goal.toml is no longer read. Enter the goal on Config → Goal."
PNG = b"\x89PNG\r\n\x1a\n" + b"body"


def trade(event_id: str, kind: EventType, day: date, qty: str, gross: str, fee: str) -> Event:
    gross_d, fee_d = Decimal(gross), Decimal(fee)
    net = gross_d + fee_d if kind == EventType.BUY else gross_d - fee_d
    return Event(
        event_id=event_id,
        type=kind,
        date=day,
        isin=ISIN,
        name="Test Inc.",
        qty=Decimal(qty),
        price=gross_d / Decimal(qty),
        gross_amount=gross_d,
        fee=fee_d,
        net_amount=net,
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )


def write_statement(data_dir: Path, qty: str, value: str) -> None:
    folder = data_dir / "raw" / "ing" / "auszug"
    folder.mkdir(parents=True)
    item = Statement(
        statement_id="test:depot:2024-12-31",
        date=date(2024, 12, 31),
        positions=(
            StatementPosition(
                isin=ISIN,
                name="Test Inc.",
                qty=Decimal(qty),
                currency="EUR",
                market_value=Decimal(value),
            ),
        ),
        source_module="test",
        source_file="depot.json",
    )
    (folder / "depot.json").write_text(item.model_dump_json(), encoding="utf-8")


def test_g_empty_folder_is_empty_not_an_error(tmp_path: Path) -> None:
    result = dashboard.load(tmp_path)

    assert result.empty is True
    assert result.summary is None
    assert result.history == []
    assert result.health.verdict == "no_evidence"


def test_missing_folder_is_empty(tmp_path: Path) -> None:
    assert dashboard.load(tmp_path / "nope").empty is True


def test_events_without_statements_are_empty(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv",
        [trade("b1", EventType.BUY, date(2024, 1, 10), "10", "1000.00", "5.00")],
    )

    result = dashboard.load(tmp_path)

    assert result.empty is True
    assert result.health.buys == 1


def test_a_summary_from_the_newest_statement(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv",
        [
            trade("b1", EventType.BUY, date(2024, 1, 10), "10", "1000.00", "5.00"),
            trade("b2", EventType.BUY, date(2024, 2, 10), "5", "550.00", "5.00"),
            trade("s1", EventType.SELL, date(2025, 3, 10), "1", "150.00", "0"),
        ],
    )
    write_statement(tmp_path, "15", "1800.00")

    result = dashboard.load(tmp_path)

    assert result.empty is False
    assert result.summary is not None
    assert result.summary.as_of == date(2024, 12, 31)
    assert result.summary.market_value == Decimal("1800.00")
    assert result.summary.cost == Decimal("1560.00")
    assert result.summary.gain == Decimal("240.00")
    assert result.summary.positions == 1
    # The sell is after the statement but still counts as realised.
    assert result.summary.realised == Decimal("150.00") - Decimal("1005.00") / 10
    assert [row.gain for row in result.holdings] == [Decimal("240.00")]
    assert [(item.label, item.weight_pct) for item in result.distribution["position"]] == [
        ("Test Inc.", Decimal("100"))
    ]


def test_uncovered_sell_makes_cost_gain_and_realised_unknown(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv",
        [
            trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00", "0"),
            trade("s1", EventType.SELL, date(2024, 3, 10), "8", "960.00", "0"),
        ],
    )
    write_statement(tmp_path, "3", "300.00")

    result = dashboard.load(tmp_path)

    assert result.summary is not None
    assert result.summary.market_value == Decimal("300.00")
    assert result.summary.cost is None
    assert result.summary.gain is None
    assert result.summary.gain_pct is None
    assert result.summary.realised is None
    assert [point.cost for point in result.history] == [None]


def test_quantity_mismatch_makes_summary_cost_unknown(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv",
        [trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00", "0")],
    )
    write_statement(tmp_path, "10", "1200.00")

    result = dashboard.load(tmp_path)

    assert result.summary is not None
    assert result.summary.cost is None
    assert result.summary.gain is None
    assert result.summary.realised == Decimal("0")


def test_incomplete_statement_on_the_same_date_is_not_picked(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv",
        [trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00", "0")],
    )
    folder = tmp_path / "raw" / "ing" / "auszug"
    folder.mkdir(parents=True)
    for statement_id, value in (("test:a", None), ("test:b", "600.00")):
        item = Statement(
            statement_id=statement_id,
            date=date(2024, 12, 31),
            positions=(
                StatementPosition(
                    isin=ISIN,
                    name="Test Inc.",
                    qty=Decimal("5"),
                    currency="EUR",
                    market_value=None if value is None else Decimal(value),
                ),
            ),
            source_module="test",
            source_file=f"{statement_id[-1]}.json",
        )
        (folder / f"{statement_id[-1]}.json").write_text(item.model_dump_json(), encoding="utf-8")

    result = dashboard.load(tmp_path)

    assert result.summary is not None
    assert result.summary.market_value == Decimal("600.00")
    assert [row.market_value for row in result.holdings] == [Decimal("600.00")]


def test_f_uncovered_sell_shows_in_health(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv",
        [
            trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00", "0"),
            trade("s1", EventType.SELL, date(2024, 3, 10), "8", "960.00", "0"),
        ],
    )
    write_statement(tmp_path, "3", "300.00")

    result = dashboard.load(tmp_path)

    assert result.health.sells_uncovered == 1
    assert result.health.verdict == "failed"
    assert [row.gain for row in result.holdings] == [None]


def test_demo_data_loads() -> None:
    result = dashboard.load(DEMO)

    assert result.empty is False
    assert result.health.verdict == "passed"
    # 23 statements and one point from the cached prices.
    assert len(result.history) == 24
    assert result.summary is not None
    assert result.summary.positions == 8


NOV_6 = date(2026, 11, 6)


def test_demo_with_prices_values_positions_at_market_and_adds_a_today_point() -> None:
    result = dashboard.load(DEMO, today=NOV_6)

    assert result.summary is not None
    # World, Health, Small Cap, Emerging and Bond have a EUR price; Tech (USD), Energy (GBP) and
    # Bank (no ticker) fall back to the statement.
    assert result.summary.positions_priced == 5
    assert result.summary.positions_unvalued == 0
    assert result.summary.price_date == date(2026, 10, 30)
    assert result.summary.as_of == date(2026, 10, 30)
    assert result.summary.statement_date == date(2026, 9, 30)
    assert result.summary.prices_stale is False
    assert len(result.history) == 24
    assert result.history[-1].date == date(2026, 10, 30)
    assert result.history[-1].market_value == result.summary.market_value
    sources = {row.name: row.value_source for row in result.holdings}
    assert sorted(sources.values()) == ["price"] * 5 + ["statement"] * 3
    assert all(row.statement_value is not None for row in result.holdings)


def test_prices_older_than_seven_days_are_stale() -> None:
    fresh = dashboard.load(DEMO, today=date(2026, 11, 6)).summary
    old = dashboard.load(DEMO, today=date(2026, 11, 7)).summary

    assert fresh is not None and old is not None
    assert fresh.prices_stale is False  # the newest price is exactly 7 days old
    assert old.prices_stale is True


def test_demo_distribution_has_its_views_and_unclassified_is_shown() -> None:
    result = dashboard.load(DEMO, today=NOV_6)

    views = {"position", "sector", "region", "asset_class", "currency", "strategy"}
    assert set(result.distribution) == views
    assert "Unclassified" in [item.label for item in result.distribution["sector"]]
    assert {item.label for item in result.distribution["currency"]} == {"EUR", "USD", "GBP"}


def test_demo_dividends_are_eur_only_and_the_rest_is_counted() -> None:
    result = dashboard.load(DEMO, today=NOV_6)

    assert result.dividends is not None
    assert result.dividends.total > 0
    assert result.dividends.not_converted_count == 12 + 6
    assert set(result.dividends.per_year) <= set(range(2021, 2027))


def test_demo_performance_and_trades() -> None:
    result = dashboard.load(DEMO, today=NOV_6)

    assert result.performance is not None
    assert result.trades is not None
    # Three positions are valued at the statement, so the returns end there, not at the prices.
    assert result.performance.as_of == date(2026, 9, 30)
    assert result.performance.without_dividends.xirr_pct is not None
    assert result.performance.with_dividends is not None
    assert result.performance.with_dividends.xirr_pct is not None
    assert [row.year for row in result.performance.without_dividends.per_year] == list(
        range(2021, 2027)
    )
    assert result.trades.realised_count == 6
    assert result.trades.realised.absolute.best


def test_demo_comparison_has_two_available_benchmarks_on_the_returns_date() -> None:
    result = dashboard.load(DEMO, today=NOV_6)

    assert result.comparison is not None
    assert result.performance is not None
    assert result.comparison.as_of == result.performance.as_of
    assert [item.ticker for item in result.comparison.benchmarks] == ["DEMIDX.DE", "DEMBIG.DE"]
    assert [item.unavailable for item in result.comparison.benchmarks] == [None, None]
    on_as_of = [point for point in result.history if point.date == result.comparison.as_of]
    assert result.comparison.mine_value == on_as_of[-1].market_value
    index, stock = result.comparison.benchmarks
    # The ETF distributes, the stock paid nothing: "with" equals "without" for the stock.
    assert index.with_dividends is not None and index.without_dividends is not None
    assert index.with_dividends.total > index.without_dividends.total
    assert stock.with_dividends is not None and stock.without_dividends is not None
    assert stock.with_dividends.total == stock.without_dividends.total


def test_demo_without_benchmarks_has_no_comparison_and_nothing_else_changes(
    tmp_path: Path,
) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "benchmarks.csv").unlink()

    without = dashboard.load(tmp_path / "demo", today=NOV_6)
    with_ = dashboard.load(DEMO, today=NOV_6)

    assert without.comparison is None
    with_.comparison = None
    assert without == with_


def test_benchmark_prices_do_not_switch_the_view_to_market_values(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo", ignore=shutil.ignore_patterns("securities.csv"))

    result = dashboard.load(tmp_path / "demo", today=NOV_6)

    assert result.summary is not None
    assert result.summary.positions_priced == 0
    assert result.summary.price_date is None


def test_a_broken_benchmarks_file_only_loses_the_comparison(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "benchmarks.csv").write_text("wrong,header\n", encoding="utf-8")

    result = dashboard.load(tmp_path / "demo")

    assert result.comparison is None
    assert result.benchmark_error == "data/benchmarks.csv: Unexpected header"
    assert result.holdings
    assert result.performance is not None
    scope = dashboard.load_scope(tmp_path / "demo", "depot")
    assert scope is not None
    assert scope.comparison is None
    assert scope.benchmark_error == result.benchmark_error


def test_a_broken_benchmark_cache_only_loses_the_comparison(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    # DEMIDX.DE is a benchmark only: no holding uses it.
    (tmp_path / "demo" / "market" / "prices" / "DEMIDX.DE.csv").write_text("wrong\n")

    result = dashboard.load(tmp_path / "demo")

    assert result.comparison is None
    assert result.benchmark_error is not None
    assert "DEMIDX.DE" in result.benchmark_error
    assert result.holdings
    assert result.performance is not None
    scope = dashboard.load_scope(tmp_path / "demo", "depot")
    assert scope is not None
    assert scope.benchmark_error == result.benchmark_error


def test_working_benchmarks_have_no_error() -> None:
    result = dashboard.load(DEMO)

    assert result.comparison is not None
    assert result.benchmark_error is None


def test_a_broken_benchmarks_file_does_not_break_an_empty_folder(tmp_path: Path) -> None:
    (tmp_path / "benchmarks.csv").write_text("wrong,header\n", encoding="utf-8")

    assert dashboard.load(tmp_path).empty is True


def test_demo_without_its_cache_still_has_returns_without_dividends(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo", ignore=shutil.ignore_patterns("market"))

    result = dashboard.load(tmp_path / "demo", today=NOV_6)

    assert result.performance is not None
    assert result.performance.without_dividends.xirr_pct is not None
    assert result.performance.with_dividends is None
    assert result.performance.dividend_effect_xirr_pp is None


def test_an_empty_folder_has_no_performance_or_trades(tmp_path: Path) -> None:
    result = dashboard.load(tmp_path)

    assert result.performance is None
    assert result.trades is None


def test_without_a_cache_the_view_is_the_statement_view(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo", ignore=shutil.ignore_patterns("market"))

    result = dashboard.load(tmp_path / "demo", today=NOV_6)

    assert result.summary is not None
    assert result.summary.positions_priced == 0
    assert result.summary.price_date is None
    assert result.summary.prices_stale is False
    assert result.summary.as_of == result.summary.statement_date == date(2026, 9, 30)
    assert len(result.history) == 23
    assert result.dividends is None
    assert {row.value_source for row in result.holdings} == {"statement"}
    assert all(row.market_value == row.statement_value for row in result.holdings)


def test_a_position_without_a_value_is_flagged_and_adds_no_chart_point(tmp_path: Path) -> None:
    other = "US5949181045"
    write_events(
        tmp_path / "events.csv",
        [
            trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00", "0"),
            trade("b2", EventType.BUY, date(2025, 2, 1), "1", "50.00", "0").model_copy(
                update={"isin": other}
            ),
        ],
    )
    write_statement(tmp_path, "5", "600.00")
    (tmp_path / "securities.csv").write_text(
        f"isin,ticker,sector,region,asset_class,currency,note\n{ISIN},TST.DE,,,,EUR,\n",
        encoding="utf-8",
    )
    write_ticker(
        tmp_path / "market",
        "TST.DE",
        TickerData(prices=[PricePoint(date(2025, 3, 1), Decimal("130"), "EUR")], dividends=[]),
    )

    result = dashboard.load(tmp_path, today=date(2025, 3, 2))

    assert result.summary is not None
    assert result.summary.market_value == Decimal("650")
    assert result.summary.positions_unvalued == 1
    assert result.summary.cost == Decimal("550.00")
    assert result.summary.gain is None
    assert len(result.history) == 1
    assert [row.market_value for row in result.holdings] == [Decimal("650"), None]


def test_a_broken_cache_raises(tmp_path: Path) -> None:
    write_events(
        tmp_path / "events.csv",
        [trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00", "0")],
    )
    write_statement(tmp_path, "5", "600.00")
    (tmp_path / "securities.csv").write_text(
        f"isin,ticker,sector,region,asset_class,currency,note\n{ISIN},TST.DE,,,,EUR,\n",
        encoding="utf-8",
    )
    (tmp_path / "market" / "prices").mkdir(parents=True)
    (tmp_path / "market" / "prices" / "TST.DE.csv").write_text("wrong\n", encoding="utf-8")

    with pytest.raises(CacheError, match="unexpected header"):
        dashboard.load(tmp_path)


def market_folder(tmp_path: Path, prices: dict[str, list[PricePoint]], extra: list[Event]) -> None:
    other = "US5949181045"
    write_events(
        tmp_path / "events.csv",
        [trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00", "0"), *extra],
    )
    write_statement(tmp_path, "5", "600.00")
    (tmp_path / "securities.csv").write_text(
        "isin,ticker,sector,region,asset_class,currency,note\n"
        f"{ISIN},AAA.DE,,,,EUR,\n{other},BBB.DE,,,,EUR,\n",
        encoding="utf-8",
    )
    for ticker, points in prices.items():
        write_ticker(tmp_path / "market", ticker, TickerData(prices=points, dividends=[]))


def test_a_trade_after_the_newest_quote_is_not_dated_before_the_trade(tmp_path: Path) -> None:
    # Quotes are from January 3, but 5 more units were bought on January 6. The chart point holds
    # those units, so it must not carry the earlier date.
    extra = [trade("b2", EventType.BUY, date(2025, 1, 6), "5", "600.00", "0")]
    market_folder(
        tmp_path, {"AAA.DE": [PricePoint(date(2025, 1, 3), Decimal("120"), "EUR")]}, extra
    )

    result = dashboard.load(tmp_path, today=date(2025, 1, 7))

    assert result.summary is not None
    assert result.summary.market_value == Decimal("1200")
    assert result.summary.as_of == date(2025, 1, 6)
    assert result.history[-1].date == date(2025, 1, 6)
    assert result.summary.price_date == date(2025, 1, 3)


def test_returns_end_on_the_statement_when_a_trade_is_newer_than_the_price(tmp_path: Path) -> None:
    extra = [trade("b2", EventType.BUY, date(2025, 1, 6), "5", "600.00", "0")]
    market_folder(
        tmp_path, {"AAA.DE": [PricePoint(date(2025, 1, 3), Decimal("120"), "EUR")]}, extra
    )

    result = dashboard.load(tmp_path, today=date(2025, 1, 7))

    assert result.summary is not None and result.performance is not None
    assert result.summary.as_of == date(2025, 1, 6)  # the chart has the "today" point
    assert result.performance.as_of == date(2024, 12, 31)  # the returns do not


def test_returns_end_today_when_every_position_is_priced_after_the_last_trade(
    tmp_path: Path,
) -> None:
    market_folder(tmp_path, {"AAA.DE": [PricePoint(date(2025, 1, 3), Decimal("120"), "EUR")]}, [])

    result = dashboard.load(tmp_path, today=date(2025, 1, 4))

    assert result.performance is not None
    assert result.performance.as_of == date(2025, 1, 3)


def test_one_stale_price_is_not_hidden_by_a_fresh_one(tmp_path: Path) -> None:
    other = "US5949181045"
    extra = [trade("b2", EventType.BUY, date(2024, 2, 1), "1", "50.00", "0")]
    extra[0] = extra[0].model_copy(update={"isin": other})
    market_folder(
        tmp_path,
        {
            "AAA.DE": [PricePoint(date(2025, 1, 3), Decimal("120"), "EUR")],
            "BBB.DE": [PricePoint(date(2024, 1, 3), Decimal("50"), "EUR")],
        },
        extra,
    )

    result = dashboard.load(tmp_path, today=date(2025, 1, 4))

    assert result.summary is not None
    assert result.summary.price_date == date(2024, 1, 3)  # the oldest price used
    assert result.summary.prices_stale is True


def test_a_broken_cache_does_not_break_an_empty_folder(tmp_path: Path) -> None:
    (tmp_path / "securities.csv").write_text("wrong,header\n", encoding="utf-8")

    assert dashboard.load(tmp_path).empty is True


def test_fetched_but_empty_dividend_files_are_known_zero_not_missing(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    for path in (tmp_path / "demo" / "market" / "dividends").glob("*.csv"):
        header = path.read_text(encoding="utf-8").splitlines()[0]
        path.write_text(header + "\n", encoding="utf-8")

    result = dashboard.load(tmp_path / "demo", today=NOV_6)

    assert result.dividends is not None
    assert result.dividends.total == 0
    assert result.performance is not None
    assert result.performance.with_dividends is not None
    assert result.comparison is not None
    for item in result.comparison.benchmarks:
        assert item.with_dividends is not None
        assert item.with_dividends.mine_xirr_pct is not None
        assert item.with_dividends.mine_total is not None


def test_demo_has_a_goal_and_a_projection_from_the_hero_value() -> None:
    result = dashboard.load(DEMO, today=NOV_6)

    assert result.summary is not None
    assert result.goal is not None
    assert result.projection is not None
    assert result.projection.unavailable is None
    assert [item.name for item in result.projection.scenarios] == [
        "pessimistic",
        "base",
        "optimistic",
    ]
    assert result.projection.start_value == result.summary.market_value
    assert result.projection.as_of == result.summary.as_of
    assert result.goal.image_count == 3
    assert result.goal.image_index == 0


def test_demo_without_a_goal_has_neither_and_nothing_else_changes(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "goal.json").unlink()

    without = dashboard.load(tmp_path / "demo", today=NOV_6)
    with_ = dashboard.load(DEMO, today=NOV_6)

    assert without.goal is None
    assert without.projection is None
    with_.goal = None
    with_.projection = None
    assert without == with_


def test_a_broken_goal_file_is_reported_and_the_rest_still_loads(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "goal.json").write_text(BROKEN_GOAL, encoding="utf-8")

    result = dashboard.load(tmp_path / "demo", today=NOV_6)

    assert result.goal_error is not None and result.goal_error.startswith("data/goal.json: target:")
    assert result.goal is None and result.projection is None
    assert result.summary is not None and result.performance is not None


def test_a_broken_goal_file_does_not_break_an_empty_folder(tmp_path: Path) -> None:
    (tmp_path / "goal.json").write_text(BROKEN_GOAL, encoding="utf-8")

    assert dashboard.load(tmp_path).empty is True


def test_a_leftover_goal_toml_is_pointed_out(tmp_path: Path) -> None:
    shutil.copytree(DEMO, tmp_path / "demo")
    (tmp_path / "demo" / "goal.toml").write_text("target = 5\n", encoding="utf-8")

    # goal.json wins, and the old file is not mentioned.
    assert dashboard.load(tmp_path / "demo", today=NOV_6).goal_error is None

    (tmp_path / "demo" / "goal.json").unlink()
    result = dashboard.load(tmp_path / "demo", today=NOV_6)

    assert result.goal_error == LEFTOVER
    assert result.goal is None and result.projection is None
    assert result.summary is not None


def age(path: Path, hours: int) -> None:
    then = time.time() - hours * 3600
    os.utime(path, (then, then))


def test_saving_a_goal_removes_the_pictures_it_dropped(tmp_path: Path) -> None:
    folder = tmp_path / "goal-images"
    kept, dropped = (save_image(folder, PNG, "image/png") for _ in range(2))
    dashboard.save_goal(tmp_path, Goal(target=Decimal(5), images=[kept, dropped]))
    goal = Goal(target=Decimal(5), images=[kept])

    dashboard.save_goal(tmp_path, goal)

    assert dashboard.load_goal(tmp_path) == goal
    assert (folder / kept).exists() and not (folder / dropped).exists()


def test_saving_a_goal_keeps_a_fresh_upload_it_does_not_list(tmp_path: Path) -> None:
    # Another tab uploaded this a moment ago and has not saved yet.
    folder = tmp_path / "goal-images"
    kept, fresh = (save_image(folder, PNG, "image/png") for _ in range(2))

    dashboard.save_goal(tmp_path, Goal(target=Decimal(5), images=[kept]))

    assert (folder / fresh).exists()


def test_saving_a_goal_removes_an_abandoned_upload_after_a_day(tmp_path: Path) -> None:
    folder = tmp_path / "goal-images"
    kept, abandoned, recent = (save_image(folder, PNG, "image/png") for _ in range(3))
    age(folder / abandoned, 25)
    age(folder / recent, 23)

    dashboard.save_goal(tmp_path, Goal(target=Decimal(5), images=[kept]))

    assert not (folder / abandoned).exists()
    assert (folder / recent).exists()


def test_saving_over_an_unreadable_goal_still_saves(tmp_path: Path) -> None:
    folder = tmp_path / "goal-images"
    kept = save_image(folder, PNG, "image/png")
    (tmp_path / "goal.json").write_text("{", encoding="utf-8")

    dashboard.save_goal(tmp_path, Goal(target=Decimal(5), images=[kept]))

    assert dashboard.load_goal(tmp_path) == Goal(target=Decimal(5), images=[kept])


def test_a_goal_with_an_unknown_picture_is_not_saved(tmp_path: Path) -> None:
    folder = tmp_path / "goal-images"
    old = save_image(folder, PNG, "image/png")
    before = Goal(target=Decimal(5), images=[old])
    dashboard.save_goal(tmp_path, before)

    with pytest.raises(GoalError, match=r"images\[0\] was not uploaded"):
        dashboard.save_goal(tmp_path, Goal(target=Decimal(6), images=[f"{0:032x}.png"]))

    assert read_goal(tmp_path / "goal.json") == before
    assert (folder / old).exists()


def test_returns_do_not_end_today_when_the_quotes_are_far_apart(tmp_path: Path) -> None:
    other = "US5949181045"
    extra = [trade("b2", EventType.BUY, date(2024, 2, 1), "1", "50.00", "0")]
    extra[0] = extra[0].model_copy(update={"isin": other})
    market_folder(
        tmp_path,
        {
            "AAA.DE": [PricePoint(date(2025, 1, 3), Decimal("120"), "EUR")],
            "BBB.DE": [PricePoint(date(2024, 3, 1), Decimal("50"), "EUR")],
        },
        extra,
    )

    result = dashboard.load(tmp_path, today=date(2025, 1, 4))

    assert result.performance is not None
    assert result.performance.as_of == date(2024, 12, 31)


def test_returns_do_not_end_before_a_later_opening_lot(tmp_path: Path) -> None:
    market_folder(tmp_path, {"AAA.DE": [PricePoint(date(2025, 1, 3), Decimal("120"), "EUR")]}, [])
    (tmp_path / "adjustments.csv").write_text(
        "kind,date,isin,new_isin,ratio,qty,cost,note\n"
        f"opening_lot,2025-01-06,{ISIN},,,5,500,late\n",
        encoding="utf-8",
    )

    result = dashboard.load(tmp_path, today=date(2025, 1, 7))

    assert result.summary is not None and result.performance is not None
    assert result.summary.as_of == date(2025, 1, 6)
    assert result.performance.as_of == date(2024, 12, 31)


AAA = ISIN
BBB = "US5949181045"


def two_etfs(tmp_path: Path, strategies: str | None) -> None:
    """AAA: 5 units bought for 500, BBB: 1 unit for 50 after the statement; both priced."""
    extra = [trade("b2", EventType.BUY, date(2025, 1, 2), "1", "50.00", "0")]
    extra[0] = extra[0].model_copy(update={"isin": BBB, "name": "Other Fund"})
    market_folder(
        tmp_path,
        {
            "AAA.DE": [PricePoint(date(2025, 1, 3), Decimal("120"), "EUR")],
            "BBB.DE": [PricePoint(date(2025, 1, 3), Decimal("60"), "EUR")],
        },
        extra,
    )
    (tmp_path / "securities.csv").write_text(
        "isin,ticker,sector,region,asset_class,currency,note\n"
        f"{AAA},AAA.DE,,,ETF,EUR,\n{BBB},BBB.DE,,,ETF,EUR,\n",
        encoding="utf-8",
    )
    if strategies is not None:
        (tmp_path / "strategies.json").write_text(strategies, encoding="utf-8")


def strategies_json(*members: tuple[str, str]) -> str:
    items = ", ".join(f'{{"isin": "{isin}", "target_pct": "{pct}"}}' for isin, pct in members)
    return (
        f'{{"version": 1, "strategies": [{{"id": "core", "name": "Core", "members": [{items}]}}]}}'
    )


def test_a_strategy_has_a_view_a_group_and_a_scope(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((AAA, "50"), (BBB, "50")))

    result = dashboard.load(tmp_path, today=date(2025, 1, 4))

    [view] = result.strategies
    # 5 x 120 = 600 and 1 x 60 = 60.
    assert view.market_value == Decimal("660")
    assert view.cost == Decimal("550")
    assert view.gain == Decimal("110")
    assert view.weight_pct == 100
    assert view.status.needs_rebalancing is True
    assert view.exact == Decimal("540")  # 600 / 0.5 - 660
    assert result.strategy_of == {AAA: "core", BBB: "core"}
    assert [item.label for item in result.distribution["strategy"]] == ["Core"]
    assert [item.id for item in result.scopes] == ["depot", "no-stocks", "strategy:core"]
    assert result.strategies_error is None


def test_without_strategies_the_rest_is_the_same(tmp_path: Path) -> None:
    two_etfs(tmp_path / "without", None)
    two_etfs(tmp_path / "with", strategies_json((AAA, "100")))

    without = dashboard.load(tmp_path / "without", today=date(2025, 1, 4))
    with_ = dashboard.load(tmp_path / "with", today=date(2025, 1, 4))

    assert without.strategies == [] and without.strategy_of == {}
    assert without.distribution["strategy"] == []
    with_.strategies, with_.strategy_of, with_.scopes = [], {}, without.scopes
    with_.distribution["strategy"] = []
    assert with_ == without


@pytest.mark.parametrize("name", ["priced", "nocache"])
def test_the_depot_scope_equals_the_dashboard(tmp_path: Path, name: str) -> None:
    folder = tmp_path / name
    shutil.copytree(DEMO, folder)
    if name == "nocache":
        shutil.rmtree(folder / "market")

    whole = dashboard.load(folder, today=NOV_6)
    scoped = dashboard.load_scope(folder, "depot", today=NOV_6)

    assert scoped is not None
    assert scoped.history == whole.history
    assert scoped.performance == whole.performance
    assert scoped.comparison == whole.comparison
    assert scoped.projection == whole.projection
    assert scoped.share_pct == 100


def test_a_scope_counts_only_its_own_isins(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((BBB, "100")))
    write_goal(tmp_path / "goal.json", Goal(target=Decimal(10000), monthly=Decimal(330)))

    scoped = dashboard.load_scope(tmp_path, "strategy:core", today=date(2025, 1, 4))

    assert scoped is not None and scoped.performance is not None
    # Bought after the statement: only the price point.
    assert [(p.date, p.market_value, p.cost) for p in scoped.history] == [
        (date(2025, 1, 3), Decimal("60"), Decimal("50"))
    ]
    assert scoped.performance.start == date(2025, 1, 2)
    # 60 of the depot's 660, so that share of the 330 a month.
    assert scoped.share_pct is not None and round(scoped.share_pct, 4) == Decimal("9.0909")
    assert scoped.projection is not None
    assert scoped.projection.start_value == Decimal("60")
    assert round(scoped.projection.monthly, 2) == Decimal("30.00")


def test_a_scope_without_a_price_cache_uses_the_statement(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((AAA, "100")))
    shutil.rmtree(tmp_path / "market")

    scoped = dashboard.load_scope(tmp_path, "strategy:core", today=date(2025, 1, 4))

    assert scoped is not None
    assert [(p.date, p.market_value) for p in scoped.history] == [
        (date(2024, 12, 31), Decimal("600.00"))
    ]


def test_a_scope_of_members_never_held_is_empty_not_an_error(tmp_path: Path) -> None:
    never = "US88160R1014"
    two_etfs(tmp_path, strategies_json((never, "100")))
    with (tmp_path / "securities.csv").open("a", encoding="utf-8") as f:
        f.write(f"{never},,,,ETF,EUR,\n")

    scoped = dashboard.load_scope(tmp_path, "strategy:core", today=date(2025, 1, 4))

    assert scoped is not None
    assert scoped.history == []
    assert scoped.performance is None and scoped.comparison is None


def test_an_unknown_scope_is_none(tmp_path: Path) -> None:
    two_etfs(tmp_path, None)

    assert dashboard.load_scope(tmp_path, "strategy:nope") is None
    assert dashboard.load_scope(tmp_path / "empty", "depot") is None


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{", "Invalid JSON"),
        (strategies_json((AAA, "90")), "add up to exactly 100"),
        (strategies_json(("US88160R1014", "100")), "no row in securities.csv"),
    ],
)
def test_a_broken_strategy_is_reported_and_the_rest_loads(
    tmp_path: Path, content: str, message: str
) -> None:
    two_etfs(tmp_path, content)

    result = dashboard.load(tmp_path, today=date(2025, 1, 4))

    assert result.strategies_error is not None and message in result.strategies_error
    assert result.strategies == []
    assert result.summary is not None and result.performance is not None


def test_a_plan_by_mode_and_target(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((AAA, "50"), (BBB, "50")))

    def plan(mode: str, amount: str | None = None, target: str = "band"):
        value = None if amount is None else Decimal(amount)
        return dashboard.load_plan(tmp_path, "core", mode, value, target)

    exact = plan("buy", target="exact")
    band = plan("buy")
    sell = plan("sell")
    assert exact is not None and exact.amount == Decimal("540")
    assert band is not None and band.amount == Decimal("430.91")  # 600 / 0.55 - 660
    assert plan("buy", "100").amount == Decimal("100")
    assert sell is not None and sell.amount == 0 and sell.plan is not None
    # Half of 660 each: sell 270 of AAA. 2.25 units of the lot bought at 100 each.
    assert sell.plan.trades[0].realised_gain == Decimal("45")
    assert dashboard.load_plan(tmp_path, "nope", "buy", None, "band") is None


def test_the_editor_offers_held_etfs_and_current_members(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((AAA, "100")))
    text = (tmp_path / "securities.csv").read_text(encoding="utf-8")
    text = text.replace(f"{AAA},AAA.DE,,,ETF", f"{AAA},AAA.DE,,,Stock")
    (tmp_path / "securities.csv").write_text(text, encoding="utf-8")

    editor = dashboard.load_editor(tmp_path)

    by_isin = {item.isin: item for item in editor.candidates}
    # The member that is now a stock stays listed, so it can be taken out.
    assert by_isin[AAA].member_of == "core" and by_isin[AAA].problem == "not_etf"
    assert by_isin[BBB].held and by_isin[BBB].member_of is None and by_isin[BBB].problem is None
    assert len(editor.problems) == 1


def test_saving_checks_the_members_and_keeps_the_old_file(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((AAA, "100")))
    before = (tmp_path / "strategies.json").read_bytes()
    bad = parse_strategies(
        {
            "version": 1,
            "strategies": [
                {
                    "id": "x",
                    "name": "X",
                    "members": [{"isin": "US88160R1014", "target_pct": "100"}],
                }
            ],
        }
    )

    with pytest.raises(StrategiesError, match="no row in securities.csv"):
        dashboard.save_strategies(tmp_path, bad)

    assert (tmp_path / "strategies.json").read_bytes() == before


def exposure_json(isin: str) -> str:
    fund = (
        f'{{"isin": "{isin}", "as_of": "2024-09-30", '
        '"countries": [{"name": "Japan", "pct": "50"}]}'
    )
    return f'{{"version": 1, "funds": [{fund}]}}'


def test_a_strategy_shows_where_its_value_is(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((AAA, "50"), (BBB, "50")))
    (tmp_path / "exposure.json").write_text(exposure_json(AAA), encoding="utf-8")

    result = dashboard.load(tmp_path, today=date(2025, 1, 4))

    [view] = result.strategies
    # AAA is worth 600, half of it in Japan. BBB (60) has no data.
    assert [(item.label, item.value) for item in view.countries.slices] == [
        ("Japan", Decimal("300")),
        ("No data", Decimal("60")),
        ("Other", Decimal("300")),
    ]
    assert view.countries.missing_isins == [BBB]
    assert view.countries.oldest_as_of == date(2024, 9, 30)
    # No sectors were entered for either.
    assert [item.label for item in view.sectors.slices] == ["No data"]
    assert result.exposure_error is None


def test_a_broken_exposure_file_is_reported_and_the_rest_loads(tmp_path: Path) -> None:
    two_etfs(tmp_path, strategies_json((AAA, "100")))
    (tmp_path / "exposure.json").write_text("{", encoding="utf-8")

    result = dashboard.load(tmp_path, today=date(2025, 1, 4))

    assert result.exposure_error is not None and "Invalid JSON" in result.exposure_error
    [view] = result.strategies
    assert [item.label for item in view.countries.slices] == ["No data"]


def etf_without_prices(tmp_path: Path, extra: list[Event]) -> None:
    """AAA: 5 units on the statement of 2024-12-31, worth 600; a strategy of AAA alone."""
    market_folder(tmp_path, {}, extra)
    (tmp_path / "securities.csv").write_text(
        f"isin,ticker,sector,region,asset_class,currency,note\n{AAA},AAA.DE,,,ETF,EUR,\n",
        encoding="utf-8",
    )
    (tmp_path / "strategies.json").write_text(strategies_json((AAA, "100")), encoding="utf-8")


@pytest.mark.parametrize(("sold", "unavailable"), [("5", "empty"), ("2", "no_value")])
def test_a_plan_without_prices_knows_what_was_sold_after_the_statement(
    tmp_path: Path, sold: str, unavailable: str
) -> None:
    etf_without_prices(
        tmp_path, [trade("s1", EventType.SELL, date(2025, 1, 6), sold, "600.00", "0")]
    )

    result = dashboard.load(tmp_path, today=date(2025, 1, 7))
    plan = dashboard.load_plan(tmp_path, "core", "sell", None, "band")

    # The holdings stay the statement's; the strategy and its plan are today's.
    assert [row.qty for row in result.holdings] == [Decimal("5")]
    assert result.strategies[0].status.unavailable == unavailable
    assert plan is not None and plan.unavailable == unavailable and plan.plan is None


def test_a_plan_without_prices_says_how_old_its_values_are(tmp_path: Path) -> None:
    etf_without_prices(tmp_path, [])

    [view] = dashboard.load(tmp_path, today=date(2025, 1, 7)).strategies

    assert view.status.total == Decimal("600")
    assert view.valued_from == date(2024, 12, 31)


def test_a_scope_starts_its_projection_where_its_history_ends(tmp_path: Path) -> None:
    etf_without_prices(tmp_path, [])
    write_goal(tmp_path / "goal.json", Goal(target=Decimal(10000)))
    # A newer statement: the ETF has a value, an unrelated position has none.
    folder = tmp_path / "raw" / "ing" / "auszug"
    newer = Statement(
        statement_id="test:depot:2025-06-30",
        date=date(2025, 6, 30),
        positions=(
            StatementPosition(
                isin=AAA,
                name="Test Inc.",
                qty=Decimal("5"),
                currency="EUR",
                market_value=Decimal("700"),
            ),
            StatementPosition(isin=BBB, name="Other", qty=Decimal("1"), currency="EUR"),
        ),
        source_module="test",
        source_file="newer.json",
    )
    (folder / "newer.json").write_text(newer.model_dump_json(), encoding="utf-8")

    scoped = dashboard.load_scope(tmp_path, "strategy:core", today=date(2025, 7, 1))

    assert scoped is not None
    assert scoped.history[-1].date == date(2025, 6, 30)
    assert scoped.history[-1].market_value == Decimal("700")
    assert scoped.projection is not None
    assert scoped.projection.as_of == date(2025, 6, 30)
    assert scoped.projection.start_value == Decimal("700")
    # The share compares both sides at the depot's own date.
    assert scoped.share_pct == 100
