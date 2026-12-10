import math
from dataclasses import replace
from datetime import date
from decimal import Decimal

from builders import ISIN, d

from gibbon_finance.analytics.market import MarketHolding, dividend_flows, dividend_sources
from gibbon_finance.analytics.trades import (
    DividendData,
    TradeRow,
    open_trades,
    rank,
    realised_trades,
    trades,
)
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.ledger.fifo import build_ledger
from gibbon_finance.market.cache import DividendPoint
from gibbon_finance.market.securities import Security

OTHER = "US5949181045"


def event(
    event_id: str,
    kind: EventType,
    day: date,
    qty: str,
    gross: str,
    isin: str = ISIN,
    name: str = "Test Inc.",
    gain_ing: str | None = None,
) -> Event:
    gross_d = d(gross)
    return Event(
        event_id=event_id,
        type=kind,
        date=day,
        isin=isin,
        name=name,
        qty=d(qty),
        price=gross_d / d(qty),
        gross_amount=gross_d,
        fee=d("0"),
        net_amount=gross_d,
        currency="EUR",
        realized_gain_ing=None if gain_ing is None else d(gain_ing),
        source_module="test",
        source_file="test.csv",
    )


def buy(event_id: str, day: date, qty: str, gross: str, isin: str = ISIN) -> Event:
    return event(event_id, EventType.BUY, day, qty, gross, isin)


def sell(
    event_id: str, day: date, qty: str, gross: str, isin: str = ISIN, gain_ing: str | None = None
) -> Event:
    return event(event_id, EventType.SELL, day, qty, gross, isin, gain_ing=gain_ing)


def near(actual: Decimal | None, expected: float) -> bool:
    return actual is not None and abs(float(actual) - expected) < 1e-7


def row(name: str, gain: str | None, pct: str | None = None, annual: str | None = None) -> TradeRow:
    return TradeRow(
        id=name,
        isin=ISIN,
        name=name,
        date=date(2024, 1, 1),
        cost=d("100"),
        value=d("100"),
        gain=d(gain or "0"),
        gain_pct=None if pct is None else d(pct),
        annualised_pct=None if annual is None else d(annual),
        held_days=10,
        verified=True,
        dividends=None,
        gain_with_dividends=d(gain or "0"),
        gain_pct_with_dividends=None if pct is None else d(pct),
        annualised_pct_with_dividends=None if annual is None else d(annual),
    )


def test_a_trade_taking_two_lots() -> None:
    events = [
        buy("b1", date(2021, 1, 1), "10", "1000"),
        buy("b2", date(2022, 1, 1), "10", "2000"),
        sell("s1", date(2023, 1, 1), "15", "3000"),
    ]

    rows, excluded = realised_trades(events, build_ledger(events, []))

    (trade,) = rows
    assert excluded == 0
    assert (trade.cost, trade.value, trade.gain) == (d("2000"), d("3000"), d("1000"))
    assert trade.gain_pct == d("50")
    # Lot 1: 10 shares, cost 1000, held 730 days. Lot 2: 5 shares, cost 1000, held 365 days.
    # Cost-weighted mean: (1000 * 730 + 1000 * 365) / 2000 = 547.5, rounded half up to 548.
    assert trade.held_days == 548
    # 1000 g^2 + 1000 g = 3000, so g = (sqrt(13) - 1) / 2 and the rate is g - 1.
    assert near(trade.annualised_pct, ((math.sqrt(13) - 1) / 2 - 1) * 100)
    assert (trade.id, trade.name, trade.date) == ("s1", "Test Inc.", date(2023, 1, 1))


def test_a_trade_held_under_a_year_is_unranked_for_the_annualised_measure_only() -> None:
    events = [
        buy("b1", date(2022, 1, 1), "10", "1000"),
        sell("s1", date(2022, 7, 20), "10", "1200"),  # 200 days
        buy("b2", date(2020, 1, 1), "10", "1000", OTHER),
        sell("s2", date(2022, 1, 1), "10", "1500", OTHER),
    ]

    rows, _ = realised_trades(events, build_ledger(events, []))

    short = next(r for r in rows if r.id == "s1")
    assert short.held_days == 200
    assert short.annualised_pct is None
    assert short.gain_pct == d("20")
    assert rank(rows, "annualised").unranked == 1
    assert rank(rows, "pct").unranked == 0
    assert rank(rows, "absolute").unranked == 0


def test_an_uncovered_sell_is_left_out_and_counted() -> None:
    events = [
        buy("b1", date(2021, 1, 1), "5", "500"),
        sell("s1", date(2021, 6, 1), "8", "960"),
        buy("b2", date(2021, 1, 1), "1", "100", OTHER),
        sell("s2", date(2021, 6, 1), "1", "150", OTHER),
    ]

    rows, excluded = realised_trades(events, build_ledger(events, []))

    assert [r.id for r in rows] == ["s2"]
    assert excluded == 1


def test_verified_follows_the_ing_figure() -> None:
    events = [
        buy("b1", date(2021, 1, 1), "1", "100"),
        sell("s1", date(2021, 6, 1), "1", "150", gain_ing="50.00"),
        buy("b2", date(2021, 1, 1), "1", "100", OTHER),
        sell("s2", date(2021, 6, 1), "1", "150", OTHER),
        buy("b3", date(2021, 1, 1), "1", "100", "US0000000002"),
        sell("s3", date(2021, 6, 1), "1", "150", "US0000000002", gain_ing="40.00"),
    ]

    rows, _ = realised_trades(events, build_ledger(events, []))

    verified = {r.id: r.verified for r in rows}
    assert verified == {"s1": True, "s2": False, "s3": False}


def test_rank_sizes_and_no_shared_row() -> None:
    for count, expected in [(1, (1, 0)), (6, (3, 3)), (12, (5, 5))]:
        rows = [row(f"r{i:02d}", str(i)) for i in range(count)]

        ranking = rank(rows, "absolute")

        assert (len(ranking.best), len(ranking.worst)) == expected
        assert not {r.id for r in ranking.best} & {r.id for r in ranking.worst}
        assert ranking.best[0].gain == d(str(count - 1))
        if ranking.worst:
            assert ranking.worst[0].gain == d("0")  # worst first


def test_ties_are_ordered_by_name() -> None:
    rows = [row("b", "5"), row("a", "5"), row("c", "1")]

    ranking = rank(rows, "absolute", n=1)

    assert [r.id for r in ranking.best] == ["a"]
    assert [r.id for r in ranking.worst] == ["c"]


def test_rows_without_the_measure_are_counted_not_ranked() -> None:
    rows = [row("a", "1", pct="10"), row("b", "2", pct=None), row("c", "3", pct="5")]

    ranking = rank(rows, "pct")

    assert ranking.unranked == 1
    assert [r.id for r in ranking.best + ranking.worst] == ["a", "c"]


def holding(isin: str, cost: str | None, value: str | None, day: date | None) -> MarketHolding:
    gain = None if cost is None or value is None else d(value) - d(cost)
    return MarketHolding(
        isin=isin,
        name="Open Inc.",
        qty=d("20"),
        cost=None if cost is None else d(cost),
        market_value=None if value is None else d(value),
        value_source="price",
        value_date=day,
        statement_value=None,
        gain=gain,
        gain_pct=None if gain is None else gain / d(cost or "1") * 100,
        weight_pct=None,
    )


def test_an_open_position_with_two_lots_of_different_dates() -> None:
    events = [
        buy("b1", date(2021, 1, 1), "10", "1000"),
        buy("b2", date(2022, 1, 1), "10", "2000"),
    ]
    ledger = build_ledger(events, [])
    holdings = [holding(ISIN, "3000", "3600", date(2023, 1, 1))]

    (trade,) = open_trades(holdings, ledger)

    # (1000 * 730 + 2000 * 365) / 3000 = 486.67 days, rounded to 487.
    assert trade.held_days == 487
    assert (trade.id, trade.gain, trade.gain_pct, trade.verified) == (ISIN, d("600"), d("20"), None)
    # 1000 g^2 + 2000 g = 3600, so g = sqrt(4.6) - 1 and the rate is g - 1.
    assert near(trade.annualised_pct, (math.sqrt(4.6) - 2) * 100)


def test_an_open_position_whose_lots_differ_from_the_holding_is_skipped() -> None:
    events = [
        buy("b1", date(2021, 1, 1), "10", "1000"),
        buy("b2", date(2022, 1, 1), "10", "2000"),
    ]
    ledger = build_ledger(events, [])
    # The statement view: the row is the position before the second buy.
    before = replace(holding(ISIN, "1000", "1100", date(2021, 6, 1)), qty=d("10"))
    # The quantity and cost match, but the value date is before the second buy.
    stale = holding(ISIN, "3000", "3600", date(2021, 6, 1))

    assert open_trades([before], ledger) == []
    assert open_trades([stale], ledger) == []


def test_open_positions_without_a_trusted_cost_or_value_are_skipped() -> None:
    events = [buy("b1", date(2021, 1, 1), "10", "1000")]
    ledger = build_ledger(events, [])

    assert open_trades([holding(ISIN, None, "1100", date(2023, 1, 1))], ledger) == []
    assert open_trades([holding(ISIN, "1000", None, None)], ledger) == []
    assert open_trades([holding(OTHER, "1000", "1100", date(2023, 1, 1))], ledger) == []


def test_trades_ties_realised_and_open_together() -> None:
    events = [
        buy("b1", date(2021, 1, 1), "10", "1000"),
        sell("s1", date(2021, 6, 1), "10", "1100"),
        buy("b2", date(2021, 1, 1), "10", "1000", OTHER),
        sell("s2", date(2021, 6, 1), "20", "2000", OTHER),
        buy("b3", date(2022, 1, 1), "4", "400", "US0000000002"),
    ]
    ledger = build_ledger(events, [])
    holdings = [replace(holding("US0000000002", "400", "440", date(2023, 1, 1)), qty=d("4"))]

    result = trades(events, ledger, holdings)

    assert result.realised_count == 1
    assert result.excluded_uncovered == 1
    assert [r.id for r in result.realised.absolute.best] == ["s1"]
    assert [r.id for r in result.open.absolute.best] == ["US0000000002"]


def paying(*points: tuple[date, str], isin: str = ISIN) -> DividendData:
    """Dividend data for one security with the given EUR payouts per unit."""
    securities = {isin: Security(isin=isin, ticker="TST.DE")}
    dividends = {"TST.DE": [DividendPoint(day, d(amount), "EUR") for day, amount in points]}
    return DividendData(sources=dividend_sources([], securities, dividends))


def test_a_sell_with_dividends_over_exactly_one_year() -> None:
    events = [
        buy("b1", date(2023, 1, 1), "10", "1000"),
        sell("s1", date(2024, 1, 1), "10", "1100"),
    ]
    data = paying((date(2024, 1, 1), "5"))

    (trade,), _ = realised_trades(events, build_ledger(events, []), data)

    assert (trade.gain, trade.dividends, trade.gain_with_dividends) == (d("100"), d("50"), d("150"))
    assert (trade.gain_pct, trade.gain_pct_with_dividends) == (d("10"), d("15"))
    # 365 days: the yearly rate is the plain gain.
    assert near(trade.annualised_pct, 10)
    assert near(trade.annualised_pct_with_dividends, 15)


def test_an_opening_lot_renamed_on_its_own_day_gets_the_portfolio_payout() -> None:
    # Line 1 opens 10 units as OTHER, line 2 renames them to ISIN on the same day, and a 2:1 split
    # of ISIN follows. The dividend of 0.50 per (adjusted) unit was paid on 10 units, so 10 x 0.50
    # x 2 = 10, not 20.
    day = date(2024, 1, 10)
    adjustments = [
        Adjustment(
            kind=AdjustmentKind.OPENING_LOT,
            date=day,
            isin=OTHER,
            qty=d("10"),
            cost=d("100"),
            note="opening",
        ),
        Adjustment(
            kind=AdjustmentKind.ISIN_CHANGE, date=day, isin=OTHER, new_isin=ISIN, note="renamed"
        ),
        Adjustment(
            kind=AdjustmentKind.SPLIT, date=date(2024, 6, 1), isin=ISIN, ratio=d("2"), note="split"
        ),
    ]
    securities = {ISIN: Security(isin=ISIN, ticker="TST.DE")}
    points = [DividendPoint(date(2024, 3, 1), d("0.50"), "EUR")]
    sources = dividend_sources(adjustments, securities, {"TST.DE": points})
    data = DividendData(adjustments=adjustments, sources=sources)
    flows, _, _ = dividend_flows([], adjustments, securities, {"TST.DE": points})
    ledger = build_ledger([], adjustments)
    holdings = [holding(ISIN, "100", "300", date(2024, 12, 31))]

    (row,) = open_trades(holdings, ledger, [], data)

    assert sum(flow.amount for flow in flows) == d("10")
    assert row.dividends == d("10")


def test_each_lot_gets_the_dividends_paid_while_it_was_held() -> None:
    events = [
        buy("b1", date(2024, 1, 1), "10", "100"),
        buy("b2", date(2024, 4, 1), "10", "100"),
        sell("s1", date(2024, 7, 1), "15", "150"),
    ]
    data = paying((date(2024, 3, 1), "1"), (date(2024, 6, 1), "1"), (date(2024, 9, 1), "1"))
    ledger = build_ledger(events, [])
    left = replace(holding(ISIN, "50", "60", date(2024, 12, 31)), qty=d("5"))

    result = trades(events, ledger, [left], data)

    assert result.realised_with_dividends is not None
    assert result.open_with_dividends is not None
    # Sold: 10 units for March and June, 5 for June. Open: 5 units for June and September.
    assert result.realised_with_dividends.absolute.best[0].dividends == d("25")
    assert result.open_with_dividends.absolute.best[0].dividends == d("10")


def test_the_rankings_with_dividends_can_have_another_order() -> None:
    events = [
        buy("b1", date(2024, 1, 1), "10", "100"),
        sell("s1", date(2024, 7, 1), "10", "120"),
        buy("b2", date(2024, 1, 1), "10", "100", OTHER),
        sell("s2", date(2024, 7, 1), "10", "110", OTHER),
    ]
    data = paying((date(2024, 3, 1), "3"), isin=OTHER)

    result = trades(events, build_ledger(events, []), [], data)

    assert [r.id for r in result.realised.absolute.best] == ["s1"]
    assert result.realised_with_dividends is not None
    # s2 gains 10 + 30. s1 has no data: it stays in the list with its price gain of 20.
    ranking = result.realised_with_dividends.absolute
    assert [r.id for r in ranking.best] == ["s2"]
    assert [(r.id, r.dividends, r.gain_with_dividends) for r in ranking.worst] == [
        ("s1", None, d("20"))
    ]
    assert result.realised_without_dividend_data == 1
    assert ranking.unranked == 0


def test_without_any_dividend_data_there_are_no_rankings_with_dividends() -> None:
    events = [buy("b1", date(2024, 1, 1), "10", "100"), sell("s1", date(2024, 7, 1), "10", "120")]

    result = trades(events, build_ledger(events, []), [])

    assert result.realised_with_dividends is None
    assert result.open_with_dividends is None
    assert result.realised_without_dividend_data == 1


def test_after_an_uncovered_sell_the_dividends_of_that_security_are_unknown() -> None:
    events = [
        buy("b1", date(2024, 1, 1), "10", "100"),
        sell("s1", date(2024, 2, 1), "5", "60"),
        sell("s2", date(2024, 7, 1), "20", "240"),
    ]
    data = paying((date(2024, 1, 15), "1"))

    (trade,), excluded = realised_trades(events, build_ledger(events, []), data)

    assert excluded == 1
    assert (trade.id, trade.dividends, trade.gain_with_dividends) == ("s1", None, trade.gain)
