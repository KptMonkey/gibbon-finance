from datetime import date
from decimal import Decimal

from builders import ISIN

from gibbon_finance.analytics.portfolio import (
    ValuePoint,
    distribution,
    holdings,
    realised_total,
    value_history,
)
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.ledger.fifo import build_ledger

OTHER = "US5949181045"


def trade(
    event_id: str,
    kind: EventType,
    day: date,
    qty: str,
    gross: str,
    fee: str = "0",
    isin: str = ISIN,
) -> Event:
    gross_d, fee_d = Decimal(gross), Decimal(fee)
    net = gross_d + fee_d if kind == EventType.BUY else gross_d - fee_d
    return Event(
        event_id=event_id,
        type=kind,
        date=day,
        isin=isin,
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


def statement(day: date, *positions: tuple[str, str, str | None]) -> Statement:
    return Statement(
        statement_id=f"test:depot:{day.isoformat()}",
        date=day,
        positions=tuple(
            StatementPosition(
                isin=isin,
                name="Test Inc.",
                qty=Decimal(qty),
                currency="EUR",
                market_value=None if value is None else Decimal(value),
            )
            for isin, qty, value in positions
        ),
        source_module="test",
        source_file="test.json",
    )


def case_a_events() -> list[Event]:
    # Net 1005.00 and 555.00, so the open cost of 15 units is 1560.00.
    return [
        trade("b1", EventType.BUY, date(2024, 1, 10), "10", "1000.00", fee="5.00"),
        trade("b2", EventType.BUY, date(2024, 2, 10), "5", "550.00", fee="5.00"),
    ]


def test_a_value_point() -> None:
    result = value_history(
        case_a_events(), [], [statement(date(2024, 12, 31), (ISIN, "15", "1800.00"))]
    )

    assert result.skipped == 0
    [point] = result.points
    assert point.date == date(2024, 12, 31)
    assert point.market_value == Decimal("1800.00")
    assert point.cost == Decimal("1560.00")


def test_b_holding_gain() -> None:
    newest = statement(date(2024, 12, 31), (ISIN, "15", "1800.00"))
    ledger = build_ledger(case_a_events(), [], as_of=newest.date)

    [row] = holdings(newest, ledger)

    assert row.cost == Decimal("1560.00")
    assert row.gain == Decimal("240.00")
    # 240 / 1560 * 100 = 15.3846..., the API rounds it to 15.38.
    assert row.gain_pct is not None
    assert row.gain_pct.quantize(Decimal("0.01")) == Decimal("15.38")


def test_c_weights() -> None:
    newest = statement(date(2024, 12, 31), (ISIN, "3", "300.00"), (OTHER, "1", "100.00"))
    events = [
        trade("b1", EventType.BUY, date(2024, 1, 10), "3", "250.00"),
        trade("b2", EventType.BUY, date(2024, 1, 10), "1", "80.00", isin=OTHER),
    ]

    rows = holdings(newest, build_ledger(events, [], as_of=newest.date))

    assert [row.isin for row in rows] == [ISIN, OTHER]
    assert [row.weight_pct for row in rows] == [Decimal("75"), Decimal("25")]


def test_d_top_n_with_other_row() -> None:
    rows = [(f"Position {n:02d}", Decimal("100")) for n in range(12)]

    result = distribution(rows, top_n=10)

    assert len(result) == 11
    assert result[-1].label == "Other (2)"
    assert (result[-1].kind, result[-1].count) == ("other", 2)
    assert {(item.kind, item.count) for item in result[:-1]} == {("item", None)}
    assert result[-1].value == Decimal("200")
    assert result[-1].weight_pct.quantize(Decimal("0.01")) == Decimal("16.67")


def test_d_without_enough_rows_there_is_no_other_row() -> None:
    result = distribution([("A", Decimal("3")), ("B", Decimal("1"))], top_n=10)

    assert [item.label for item in result] == ["A", "B"]
    assert distribution([], top_n=10) == []


def test_e_realised_total() -> None:
    events = [
        *case_a_events(),
        trade("s1", EventType.SELL, date(2024, 3, 10), "12", "1440.00", fee="5.00"),
    ]

    # Sold 12 for 1435.00. Cost: all of lot 1 (1005.00) and 2 of lot 2 (222.00) = 1227.00.
    assert realised_total(build_ledger(events, [])) == Decimal("208.00")


def test_f_uncovered_sell_leaves_no_cost() -> None:
    events = [
        trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00"),
        trade("b2", EventType.BUY, date(2024, 1, 11), "10", "900.00", isin=OTHER),
        trade("s1", EventType.SELL, date(2024, 3, 10), "8", "960.00"),
    ]
    newest = statement(date(2024, 12, 31), (ISIN, "3", "300.00"), (OTHER, "10", "1000.00"))
    ledger = build_ledger(events, [], as_of=newest.date)

    rows = {row.isin: row for row in holdings(newest, ledger)}

    assert len(ledger.uncovered) == 1
    assert rows[ISIN].cost is None
    assert rows[ISIN].gain is None
    assert rows[ISIN].gain_pct is None
    # The other ISIN is not affected.
    assert rows[OTHER].gain == Decimal("100.00")


def test_g_empty_input() -> None:
    result = value_history([], [], [])

    assert result.points == []
    assert result.skipped == 0
    assert holdings(statement(date(2024, 12, 31)), build_ledger([], [])) == []


def test_h_incomplete_statement_is_skipped_and_counted() -> None:
    statements = [
        statement(date(2024, 6, 30), (ISIN, "15", None)),
        statement(date(2024, 12, 31), (ISIN, "15", "1800.00")),
    ]

    result = value_history(case_a_events(), [], statements)

    assert [point.date for point in result.points] == [date(2024, 12, 31)]
    assert result.skipped == 1


def test_position_without_value_is_listed_last() -> None:
    newest = statement(date(2024, 12, 31), (ISIN, "3", None), (OTHER, "1", "100.00"))

    rows = holdings(newest, build_ledger([], []))

    assert [row.isin for row in rows] == [OTHER, ISIN]
    assert rows[1].market_value is None
    assert rows[1].weight_pct is None


def test_i_quantity_mismatch_leaves_no_cost() -> None:
    # The ledger holds 5 units for 500.00, the statement prints 10 units worth 1200.00.
    events = [trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00")]
    newest = statement(date(2024, 12, 31), (ISIN, "10", "1200.00"))
    ledger = build_ledger(events, [], as_of=newest.date)

    [row] = holdings(newest, ledger)
    history = value_history(events, [], [newest])

    assert row.cost is None
    assert row.gain is None
    assert row.gain_pct is None
    assert history.points[0].market_value == Decimal("1200.00")
    assert history.points[0].cost is None


def test_i_quantity_within_printed_precision_still_counts() -> None:
    # 0.33333 units in the ledger, printed as 0.3333: the same rule as reconcile.
    events = [trade("b1", EventType.BUY, date(2024, 1, 10), "0.33333", "100.00")]
    newest = statement(date(2024, 12, 31), (ISIN, "0.3333", "120.00"))

    [row] = holdings(newest, build_ledger(events, [], as_of=newest.date))

    assert row.cost == Decimal("100.00")
    assert row.gain == Decimal("20.00")


def test_j_uncovered_sell_makes_totals_unknown() -> None:
    events = [
        trade("b1", EventType.BUY, date(2024, 1, 10), "5", "500.00"),
        trade("s1", EventType.SELL, date(2024, 3, 10), "8", "960.00"),
    ]
    newest = statement(date(2024, 12, 31), (OTHER, "1", "100.00"))

    assert realised_total(build_ledger(events, [])) is None
    assert value_history(events, [], [newest]).points[0].cost is None


def two_isin_history() -> tuple[list[Event], list[Statement]]:
    events = [
        trade("b1", EventType.BUY, date(2024, 1, 10), "10", "1000.00", fee="5.00"),
        trade("b2", EventType.BUY, date(2024, 6, 1), "4", "400.00", isin=OTHER),
    ]
    statements = [
        statement(date(2024, 3, 31), (ISIN, "10", "1100.00")),
        # The first ISIN has no value here, and 11 units against the ledger's 10.
        statement(date(2024, 6, 30), (ISIN, "11", None), (OTHER, "4", "420.00")),
        statement(date(2024, 12, 31), (ISIN, "10", "1200.00"), (OTHER, "4", "480.00")),
    ]
    return events, statements


def test_a_scope_sums_only_its_positions_from_its_first_flow() -> None:
    events, statements = two_isin_history()

    result = value_history(events, [], statements, isins=frozenset({OTHER}))

    # No point for March: the scope did not exist. June is complete for this scope.
    assert result.points == [
        ValuePoint(date(2024, 6, 30), Decimal("420.00"), Decimal("400.00")),
        ValuePoint(date(2024, 12, 31), Decimal("480.00"), Decimal("400.00")),
    ]
    assert result.skipped == 0


def test_a_scope_with_a_missing_value_skips_that_statement() -> None:
    events, statements = two_isin_history()

    result = value_history(events, [], statements, isins=frozenset({ISIN}))

    assert [point.date for point in result.points] == [date(2024, 3, 31), date(2024, 12, 31)]
    assert [point.cost for point in result.points] == [Decimal("1005.00")] * 2
    assert result.skipped == 1


def test_a_quantity_mismatch_outside_the_scope_keeps_its_cost() -> None:
    events, _ = two_isin_history()
    wrong = statement(date(2024, 12, 31), (ISIN, "99", "1.00"), (OTHER, "4", "480.00"))

    scoped = value_history(events, [], [wrong], isins=frozenset({OTHER}))
    whole = value_history(events, [], [wrong])

    assert scoped.points[0].cost == Decimal("400.00")
    assert whole.points[0].cost is None


def test_a_scope_that_was_never_held_has_no_history() -> None:
    events, statements = two_isin_history()

    result = value_history(events, [], statements, isins=frozenset({"XX0DEMONONE1"}))

    assert result.points == [] and result.skipped == 0
