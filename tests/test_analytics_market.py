from datetime import date
from decimal import Decimal

from builders import ISIN

from gibbon_finance.analytics.market import (
    DividendFlow,
    by_attribute,
    current_holdings,
    dividend_flows,
    dividend_sources,
    estimated_dividends,
    isins_without_dividend_data,
    lot_dividends,
)
from gibbon_finance.analytics.portfolio import distribution
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.ledger.fifo import build_ledger
from gibbon_finance.market.cache import DividendPoint, PricePoint
from gibbon_finance.market.securities import Security

OTHER = "US5949181045"
STATEMENT_DAY = date(2024, 12, 31)


def trade(
    event_id: str,
    kind: EventType,
    day: date,
    qty: str,
    gross: str,
    isin: str = ISIN,
) -> Event:
    gross_d = Decimal(gross)
    return Event(
        event_id=event_id,
        type=kind,
        date=day,
        isin=isin,
        name="Test Inc.",
        qty=Decimal(qty),
        price=gross_d / Decimal(qty),
        gross_amount=gross_d,
        fee=Decimal("0"),
        net_amount=gross_d,
        currency="EUR",
        source_module="test",
        source_file="test.csv",
    )


def buy(event_id: str, day: date, qty: str, gross: str, isin: str = ISIN) -> Event:
    return trade(event_id, EventType.BUY, day, qty, gross, isin)


def statement(*positions: tuple[str, str, str | None]) -> Statement:
    return Statement(
        statement_id="test:depot",
        date=STATEMENT_DAY,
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


def holdings_for(
    events: list[Event],
    stmt: Statement,
    prices: dict[str, list[PricePoint]] | None = None,
    securities: dict[str, Security] | None = None,
):
    return current_holdings(
        build_ledger(events, []),
        build_ledger(events, [], as_of=stmt.date),
        securities if securities is not None else {ISIN: Security(isin=ISIN, ticker="TST.DE")},
        prices or {},
        stmt,
    )


def price(day: date, close: str, currency: str = "EUR") -> PricePoint:
    return PricePoint(day, Decimal(close), currency)


def case_events() -> list[Event]:
    # 15 units for 1560.00.
    return [buy("b1", date(2024, 1, 10), "15", "1560.00")]


def test_a_price_values_the_position() -> None:
    prices = {
        "TST.DE": [price(date(2025, 1, 2), "119"), price(date(2025, 1, 3), "120.00")],
    }

    [row] = holdings_for(case_events(), statement((ISIN, "15", "1700.00")), prices)

    assert row.market_value == Decimal("1800.00")
    assert row.value_source == "price"
    assert row.value_date == date(2025, 1, 3)
    assert row.statement_value == Decimal("1700.00")
    assert row.cost == Decimal("1560.00")
    assert row.gain == Decimal("240.00")
    assert row.weight_pct == Decimal("100")


def test_b_no_price_falls_back_to_the_statement() -> None:
    [row] = holdings_for(case_events(), statement((ISIN, "15", "1700.00")))

    assert row.market_value == Decimal("1700.00")
    assert row.value_source == "statement"
    assert row.value_date == STATEMENT_DAY


def test_c_a_usd_price_is_unusable() -> None:
    prices = {"TST.DE": [price(date(2025, 1, 3), "120.00", "USD")]}

    [row] = holdings_for(case_events(), statement((ISIN, "15", "1700.00")), prices)

    assert row.market_value == Decimal("1700.00")
    assert row.value_source == "statement"


def test_d_a_new_position_without_a_price_is_listed_without_a_value() -> None:
    events = [*case_events(), buy("b2", date(2025, 2, 1), "2", "200.00", isin=OTHER)]
    stmt = statement((ISIN, "15", "1700.00"))

    rows = holdings_for(events, stmt)

    assert [row.isin for row in rows] == [ISIN, OTHER]
    assert rows[1].market_value is None
    assert rows[1].value_source is None
    assert rows[1].cost == Decimal("200.00")
    assert rows[1].gain is None
    assert rows[1].weight_pct is None


def test_a_statement_value_is_not_reused_after_the_quantity_changed() -> None:
    events = [*case_events(), buy("b2", date(2025, 2, 1), "5", "500.00")]

    [row] = holdings_for(events, statement((ISIN, "15", "1700.00")))

    assert row.qty == Decimal("20")
    assert row.market_value is None
    assert row.statement_value == Decimal("1700.00")


def test_a_position_sold_since_the_statement_is_not_listed() -> None:
    events = [*case_events(), trade("s1", EventType.SELL, date(2025, 2, 1), "15", "1800.00")]

    assert holdings_for(events, statement((ISIN, "15", "1700.00"))) == []


def test_a_price_applies_to_a_quantity_bought_after_the_statement() -> None:
    events = [*case_events(), buy("b2", date(2025, 2, 1), "5", "500.00")]
    prices = {"TST.DE": [price(date(2025, 3, 1), "100")]}

    [row] = holdings_for(events, statement((ISIN, "15", "1700.00")), prices)

    assert row.market_value == Decimal("2000")
    assert row.cost == Decimal("2060.00")
    assert row.gain == Decimal("-60.00")


def test_a_quantity_mismatch_leaves_no_cost_but_keeps_the_price_value() -> None:
    events = [buy("b1", date(2024, 1, 10), "5", "500.00")]
    prices = {"TST.DE": [price(date(2025, 1, 3), "120")]}

    [row] = holdings_for(events, statement((ISIN, "10", "1200.00")), prices)

    assert row.market_value == Decimal("600")
    assert row.cost is None
    assert row.gain is None


def test_a_statement_position_missing_from_the_ledger_is_still_listed() -> None:
    [row] = holdings_for([], statement((ISIN, "3", "300.00")))

    assert row.qty == Decimal("3")
    assert row.market_value == Decimal("300.00")
    assert row.cost is None


def test_weights_and_order() -> None:
    events = [*case_events(), buy("b2", date(2024, 1, 11), "1", "80.00", isin=OTHER)]
    stmt = statement((ISIN, "15", "300.00"), (OTHER, "1", "100.00"))

    rows = holdings_for(events, stmt)

    assert [row.isin for row in rows] == [ISIN, OTHER]
    assert [row.weight_pct for row in rows] == [Decimal("75"), Decimal("25")]


def test_e_attribute_with_unclassified() -> None:
    securities = {
        ISIN: Security(isin=ISIN, ticker="TST.DE", sector="Tech"),
        OTHER: Security(isin=OTHER, ticker="OTH.DE"),
    }
    events = [*case_events(), buy("b2", date(2024, 1, 11), "1", "80.00", isin=OTHER)]
    stmt = statement((ISIN, "15", "300.00"), (OTHER, "1", "100.00"))
    rows = holdings_for(events, stmt, securities=securities)

    result = by_attribute(rows, securities, "sector")

    assert [(item.label, item.weight_pct) for item in result] == [
        ("Tech", Decimal("75")),
        ("Unclassified", Decimal("25")),
    ]
    assert [item.kind for item in result] == ["item", "unclassified"]


def test_only_by_attribute_marks_unclassified_so_a_position_of_that_name_stays_an_item() -> None:
    result = distribution([("Unclassified", Decimal("1"))])

    assert [item.kind for item in result] == ["item"]


def test_an_isin_missing_from_the_map_is_unclassified_and_a_missing_value_is_left_out() -> None:
    events = [*case_events(), buy("b2", date(2025, 2, 1), "2", "200.00", isin=OTHER)]
    rows = holdings_for(events, statement((ISIN, "15", "300.00")), securities={})

    result = by_attribute(rows, {}, "currency")

    assert [(item.label, item.value) for item in result] == [("Unclassified", Decimal("300.00"))]


def dividend_events(qty: str = "10") -> list[Event]:
    return [buy("b1", date(2020, 1, 10), qty, "1000.00")]


def div(day: date, amount: str, currency: str = "EUR") -> DividendPoint:
    return DividendPoint(day, Decimal(amount), currency)


MAP = {ISIN: Security(isin=ISIN, ticker="TST.DE")}


def test_f_dividend_on_the_quantity_held_the_day_before() -> None:
    result = estimated_dividends(
        dividend_events(), [], MAP, {"TST.DE": [div(date(2021, 3, 5), "0.50")]}
    )

    assert result.total == Decimal("5.00")
    assert result.per_year == {2021: Decimal("5.00")}
    assert result.not_converted_count == 0


def test_g_bought_on_the_ex_date_gets_nothing() -> None:
    events = [buy("b1", date(2021, 3, 5), "10", "1000.00")]

    result = estimated_dividends(events, [], MAP, {"TST.DE": [div(date(2021, 3, 5), "0.50")]})

    assert result.total == Decimal("0")
    assert result.per_year == {}


def test_h_a_later_split_scales_the_adjusted_amount() -> None:
    # Yahoo's 0.25 is per post-split share. 2 shares held then, 4-for-1 later: 2 x 0.25 x 4.
    events = [buy("b1", date(2019, 1, 10), "2", "400.00")]
    split = Adjustment(
        kind=AdjustmentKind.SPLIT,
        date=date(2020, 8, 31),
        isin=ISIN,
        ratio=Decimal("4"),
        note="split",
    )

    result = estimated_dividends(events, [split], MAP, {"TST.DE": [div(date(2020, 5, 1), "0.25")]})

    assert result.total == Decimal("2.00")


def test_a_split_before_the_ex_date_does_not_scale_the_amount() -> None:
    events = [buy("b1", date(2019, 1, 10), "2", "400.00")]
    split = Adjustment(
        kind=AdjustmentKind.SPLIT,
        date=date(2020, 2, 1),
        isin=ISIN,
        ratio=Decimal("4"),
        note="split",
    )

    result = estimated_dividends(events, [split], MAP, {"TST.DE": [div(date(2020, 5, 1), "0.25")]})

    # The ledger already holds 8 shares on 2020-04-30.
    assert result.total == Decimal("2.00")


def test_i_a_usd_dividend_is_counted_but_not_added() -> None:
    dividends = {"TST.DE": [div(date(2021, 3, 5), "0.50", "USD"), div(date(2021, 6, 5), "1.00")]}

    result = estimated_dividends(dividend_events(), [], MAP, dividends)

    assert result.total == Decimal("10.00")
    assert result.not_converted_count == 1


def test_dividends_add_up_per_year_and_skip_unmapped_tickers() -> None:
    securities = {**MAP, OTHER: Security(isin=OTHER)}
    dividends = {
        "TST.DE": [
            div(date(2021, 3, 5), "0.50"),
            div(date(2021, 9, 5), "0.50"),
            div(date(2022, 3, 5), "0.40"),
        ],
        "NOT.MAPPED": [div(date(2021, 3, 5), "9.99")],
    }

    result = estimated_dividends(dividend_events(), [], securities, dividends)

    assert result.per_year == {2021: Decimal("10.00"), 2022: Decimal("4.00")}
    assert result.total == Decimal("14.00")


def test_no_dividends() -> None:
    result = estimated_dividends([], [], {}, {})

    assert result.total == Decimal("0")
    assert result.per_year == {}
    assert result.not_converted_count == 0


def test_a_price_older_than_the_statement_loses_to_the_statement_value() -> None:
    prices = {"TST.DE": [price(date(2024, 6, 1), "120.00")]}

    [row] = holdings_for(case_events(), statement((ISIN, "15", "1700.00")), prices)

    assert row.value_source == "statement"
    assert row.market_value == Decimal("1700.00")


def test_an_old_price_still_values_a_quantity_the_statement_does_not_cover() -> None:
    events = [*case_events(), buy("b2", date(2025, 2, 1), "5", "500.00")]
    prices = {"TST.DE": [price(date(2024, 6, 1), "100")]}

    [row] = holdings_for(events, statement((ISIN, "15", "1700.00")), prices)

    assert row.value_source == "price"
    assert row.market_value == Decimal("2000")


def rename(day: date, old: str = OTHER, new: str = ISIN) -> Adjustment:
    return Adjustment(
        kind=AdjustmentKind.ISIN_CHANGE, date=day, isin=old, new_isin=new, note="renamed"
    )


def test_dividends_before_an_isin_change_are_kept() -> None:
    # Bought as OTHER, renamed to ISIN in 2022. The map has only the current ISIN.
    events = [buy("b1", date(2020, 1, 10), "10", "1000.00", isin=OTHER)]
    dividends = {"TST.DE": [div(date(2021, 3, 5), "0.50"), div(date(2023, 3, 5), "0.50")]}

    result = estimated_dividends(events, [rename(date(2022, 1, 3))], MAP, dividends)

    assert result.per_year == {2021: Decimal("5.00"), 2023: Decimal("5.00")}


def test_the_isin_lineage_follows_two_renames_and_their_splits() -> None:
    third = "US88160R1014"
    events = [buy("b1", date(2019, 1, 10), "2", "400.00", isin=third)]
    adjustments = [
        rename(date(2020, 1, 3), old=third, new=OTHER),
        rename(date(2022, 1, 3), old=OTHER, new=ISIN),
        # A split recorded under the middle ISIN, after the ex-date.
        Adjustment(
            kind=AdjustmentKind.SPLIT,
            date=date(2021, 6, 1),
            isin=OTHER,
            ratio=Decimal("4"),
            note="split",
        ),
    ]

    result = estimated_dividends(
        events, adjustments, MAP, {"TST.DE": [div(date(2020, 5, 1), "0.25")]}
    )

    # 2 shares held, the 4-for-1 split came later: 2 x 0.25 x 4.
    assert result.total == Decimal("2.00")


def test_a_dividend_after_an_uncovered_sell_is_marked_uncertain() -> None:
    events = [
        buy("b1", date(2020, 1, 10), "5", "500.00"),
        trade("s1", EventType.SELL, date(2020, 6, 1), "8", "960.00"),
    ]
    dividends = {"TST.DE": [div(date(2020, 3, 5), "0.50"), div(date(2021, 3, 5), "0.50")]}

    result = estimated_dividends(events, [], MAP, dividends)

    # The 2020 dividend is before the sell; only the 2021 one rests on an unknown quantity.
    assert result.uncertain_count == 1
    assert result.total == Decimal("2.50")


def test_dividend_flows_list_each_ex_date_and_amount() -> None:
    dividends = {"TST.DE": [div(date(2021, 3, 5), "0.50"), div(date(2022, 3, 5), "0.40")]}

    flows, not_converted, uncertain = dividend_flows(dividend_events(), [], MAP, dividends)

    assert flows == [
        DividendFlow(date(2021, 3, 5), ISIN, Decimal("5.00")),
        DividendFlow(date(2022, 3, 5), ISIN, Decimal("4.00")),
    ]
    assert (not_converted, uncertain) == (0, 0)


def test_a_sold_isin_with_no_map_row_has_no_dividend_data() -> None:
    events = [
        *dividend_events(),
        buy("b2", date(2020, 2, 10), "5", "500.00", isin=OTHER),
        trade("s2", EventType.SELL, date(2020, 8, 1), "5", "600.00", isin=OTHER),
    ]

    assert isins_without_dividend_data(events, [], MAP, {"TST.DE": []}) == 1


def test_an_isin_in_the_map_without_a_ticker_has_no_dividend_data() -> None:
    securities = {ISIN: Security(isin=ISIN)}

    assert isins_without_dividend_data(dividend_events(), [], securities, {}) == 1


def test_a_ticker_whose_dividends_were_not_fetched_has_no_dividend_data() -> None:
    # A fetched ticker with no dividends (an empty list) is covered; a missing one is not.
    assert isins_without_dividend_data(dividend_events(), [], MAP, {"TST.DE": []}) == 0
    assert isins_without_dividend_data(dividend_events(), [], MAP, {}) == 1


def test_an_old_isin_renamed_to_a_mapped_one_has_dividend_data() -> None:
    events = [buy("b1", date(2020, 1, 10), "10", "1000.00", isin=OTHER)]

    assert isins_without_dividend_data(events, [rename(date(2022, 1, 3))], MAP, {"TST.DE": []}) == 0


def test_data_for_the_old_isin_alone_does_not_cover_the_time_after_a_rename() -> None:
    events = [buy("b1", date(2020, 1, 10), "10", "1000.00", isin=OTHER)]
    changes = [rename(date(2022, 1, 3))]
    old_only = {OTHER: Security(isin=OTHER, ticker="OLD.DE")}
    data = {"OLD.DE": [div(date(2021, 3, 5), "1.00")]}
    sources = dividend_sources(changes, old_only, data)

    def of_lot(end: date) -> list[DividendFlow] | None:
        return lot_dividends(sources, changes, OTHER, Decimal("10"), date(2020, 1, 10), end)

    assert of_lot(date(2024, 1, 1)) is None
    # Sold on the day of the rename, or before it: the old data is the whole answer.
    assert of_lot(date(2022, 1, 3)) is not None
    assert isins_without_dividend_data(events, changes, old_only, data) == 1
    # Without data for either, it is still one security.
    assert isins_without_dividend_data(events, changes, {}, {}) == 1


def test_an_opening_lot_isin_without_a_map_row_has_no_dividend_data() -> None:
    adjustments = [
        Adjustment(
            kind=AdjustmentKind.OPENING_LOT,
            date=date(2019, 5, 1),
            isin=OTHER,
            qty=Decimal("5"),
            cost=Decimal("250.00"),
            note="predates the Kauf PDFs",
        )
    ]

    assert isins_without_dividend_data([], adjustments, MAP, {"TST.DE": []}) == 1


def test_dividends_without_uncovered_sells_are_not_uncertain() -> None:
    result = estimated_dividends(
        dividend_events(), [], MAP, {"TST.DE": [div(date(2021, 3, 5), "0.50")]}
    )

    assert result.uncertain_count == 0


def test_a_renamed_isin_with_both_rows_in_the_map_pays_each_dividend_once() -> None:
    events = [buy("b1", date(2020, 1, 10), "10", "1000.00", isin=OTHER)]
    securities = {**MAP, OTHER: MAP[ISIN].model_copy(update={"isin": OTHER})}
    dividends = {"TST.DE": [div(date(2021, 3, 5), "1.00"), div(date(2023, 3, 5), "1.00")]}

    flows, _, _ = dividend_flows(events, [rename(date(2022, 1, 3))], securities, dividends)

    assert flows == [
        DividendFlow(date=date(2021, 3, 5), isin=ISIN, amount=Decimal("10.00")),
        DividendFlow(date=date(2023, 3, 5), isin=ISIN, amount=Decimal("10.00")),
    ]


def test_missing_dividend_data_can_be_counted_for_a_scope() -> None:
    events = [
        buy("b1", date(2024, 1, 10), "1", "10.00"),
        buy("b2", date(2024, 1, 10), "1", "10.00", isin=OTHER),
    ]

    def count(isins: frozenset[str] | None) -> int:
        return isins_without_dividend_data(events, [], {}, {}, isins=isins)

    assert (count(None), count(frozenset({OTHER})), count(frozenset())) == (2, 1, 0)


def split(day: date, ratio: str, isin: str = ISIN) -> Adjustment:
    return Adjustment(
        kind=AdjustmentKind.SPLIT, date=day, isin=isin, ratio=Decimal(ratio), note="split"
    )


def lot_total(
    points: list[DividendPoint],
    qty: str,
    start: date,
    end: date,
    adjustments: list[Adjustment] | None = None,
    isin: str = ISIN,
) -> Decimal | None:
    changes = adjustments or []
    sources = dividend_sources(changes, MAP, {"TST.DE": points})
    flows = lot_dividends(sources, changes, isin, Decimal(qty), start, end)
    return None if flows is None else sum((flow.amount for flow in flows), Decimal("0"))


def test_a_lot_gets_the_dividends_after_it_was_bought_up_to_its_end() -> None:
    points = [div(date(2024, 1, 10), "1"), div(date(2024, 3, 1), "2"), div(date(2024, 6, 1), "4")]
    # The ex-date on the buy day does not count, the one on the last day does.
    assert lot_total(points, "10", date(2024, 1, 10), date(2024, 6, 1)) == Decimal("60")


def test_a_lot_over_a_split_between_two_ex_dates() -> None:
    # 10 units, split 4:1 in June. Yahoo shows the March payout of 1.00 as 0.25.
    points = [div(date(2024, 3, 1), "0.25"), div(date(2024, 9, 1), "0.30")]
    adjustments = [split(date(2024, 6, 1), "4")]
    # March: 10 units x 1.00. September: 40 units x 0.30.
    total = lot_total(points, "40", date(2024, 1, 10), date(2024, 12, 31), adjustments)
    assert total == Decimal("22")


def test_a_split_on_the_ex_date_is_not_yet_in_the_quantity() -> None:
    points = [div(date(2024, 6, 1), "1")]
    adjustments = [split(date(2024, 6, 1), "4")]
    flows, _, _ = dividend_flows(dividend_events(), adjustments, MAP, {"TST.DE": points})
    total = lot_total(points, "40", date(2024, 1, 10), date(2024, 12, 31), adjustments)
    assert total == sum(flow.amount for flow in flows) == Decimal("10")


def test_a_lot_held_under_an_old_isin_is_converted_by_the_rename_ratio() -> None:
    points = [div(date(2024, 3, 1), "1"), div(date(2024, 9, 1), "1")]
    renamed = rename(date(2024, 6, 1)).model_copy(update={"ratio": Decimal("2")})
    # 10 old units became 20 new ones.
    total = lot_total(points, "20", date(2024, 1, 10), date(2024, 12, 31), [renamed], isin=OTHER)
    assert total == Decimal("30")
    # A lot bought under the new ISIN is not touched by that rename.
    own = lot_total(points, "20", date(2024, 1, 10), date(2024, 12, 31), [renamed])
    assert own == Decimal("40")


def test_a_lot_without_dividend_data_is_unknown_not_zero() -> None:
    assert lot_total([], "10", date(2024, 1, 10), date(2024, 12, 31)) == Decimal("0")
    assert lot_total([], "10", date(2024, 1, 10), date(2024, 12, 31), isin=OTHER) is None


def test_all_lots_together_get_exactly_the_dividend_flows() -> None:
    events = [
        buy("b1", date(2024, 1, 10), "10", "100", isin=OTHER),
        buy("b2", date(2024, 4, 10), "5", "60", isin=OTHER),
        trade("s1", EventType.SELL, date(2024, 8, 1), "24", "400", isin=ISIN),
        buy("b3", date(2024, 10, 1), "3", "50"),
    ]
    adjustments = [split(date(2024, 5, 1), "2", OTHER), rename(date(2024, 7, 1))]
    points = [div(date(2024, month, 15), "0.5") for month in range(1, 13)]
    securities = MAP
    flows, _, _ = dividend_flows(events, adjustments, securities, {"TST.DE": points})
    sources = dividend_sources(adjustments, securities, {"TST.DE": points})

    ledger = build_ledger(events, adjustments)
    origins = {event.event_id: event.isin for event in events}
    last = date(2024, 12, 31)
    lots = [(lot, sale.date, sale.date) for sale in ledger.disposals for lot in sale.taken]
    lots += [
        (lot, last, date.max) for position in ledger.positions.values() for lot in position.lots
    ]
    paid = Decimal("0")
    for lot, end, qty_date in lots:
        of_lot = lot_dividends(
            sources, adjustments, origins[lot.source_id], lot.qty, lot.date, end, qty_date
        )
        assert of_lot is not None
        paid += sum((flow.amount for flow in of_lot), Decimal("0"))

    assert paid == sum(flow.amount for flow in flows)
    assert paid > 0


def test_a_rename_on_the_day_of_an_opening_lot_applies_to_the_lot() -> None:
    # Same day, in file order: the ledger opens the lot as OTHER, then renames it to ISIN, so
    # the 2:1 split of ISIN later reaches it. The payout of 10 x 0.50 x 2 is paid once.
    day = date(2024, 1, 10)
    adjustments = [
        Adjustment(
            kind=AdjustmentKind.OPENING_LOT,
            date=day,
            isin=OTHER,
            qty=Decimal("10"),
            cost=Decimal("100"),
            note="opening",
        ),
        rename(day),
        split(date(2024, 6, 1), "2"),
    ]
    points = [div(date(2024, 3, 1), "0.50")]
    flows, _, _ = dividend_flows([], adjustments, MAP, {"TST.DE": points})
    sources = dividend_sources(adjustments, MAP, {"TST.DE": points})
    portfolio = sum(flow.amount for flow in flows)

    # 20 units after the split; the lot came from line 1.
    of_lot = lot_dividends(
        sources, adjustments, OTHER, Decimal("20"), day, date(2024, 12, 31), after_line=1
    )

    assert portfolio == Decimal("10")
    assert of_lot is not None
    assert sum(flow.amount for flow in of_lot) == portfolio


def test_a_lot_from_a_trade_gets_none_of_the_adjustments_of_its_first_day() -> None:
    # Bought on the day of a rename (buys come after the day's adjustments): already under ISIN.
    day = date(2024, 1, 10)
    adjustments = [rename(day)]
    points = [div(date(2024, 3, 1), "1")]
    sources = dividend_sources(adjustments, MAP, {"TST.DE": points})

    flows = lot_dividends(sources, adjustments, ISIN, Decimal("10"), day, date(2024, 12, 31))

    assert flows is not None
    assert sum(flow.amount for flow in flows) == Decimal("10")


def test_an_adjustment_before_the_opening_lot_on_its_day_does_not_apply() -> None:
    # The rename is on line 1, the lot on line 2: the lot opens as OTHER after the rename ran.
    day = date(2024, 1, 10)
    opening = Adjustment(
        kind=AdjustmentKind.OPENING_LOT,
        date=day,
        isin=OTHER,
        qty=Decimal("10"),
        cost=Decimal("100"),
        note="opening",
    )
    adjustments = [rename(day), opening]
    sources = dividend_sources(adjustments, MAP, {"TST.DE": [div(date(2024, 3, 1), "1")]})

    flows = lot_dividends(
        sources, adjustments, OTHER, Decimal("10"), day, date(2024, 12, 31), after_line=2
    )

    assert flows is not None
    assert sum(flow.amount for flow in flows) == Decimal("10")


def test_a_lot_paid_in_another_currency_has_an_unknown_amount() -> None:
    points = [div(date(2024, 3, 1), "1"), div(date(2024, 6, 1), "1", "USD")]
    assert lot_total(points, "10", date(2024, 1, 10), date(2024, 12, 31)) is None
    # Not held on the USD ex-date: the EUR payout is the whole answer.
    assert lot_total(points, "10", date(2024, 1, 10), date(2024, 5, 31)) == Decimal("10")
