"""Best and worst trades: each sell (realised) and each open position (unrealised), ranked by
€ gain, % gain and % p.a., on the price alone and with the estimated dividends. Before tax, after
fees. Exact Decimal, no rounding: the API rounds."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from gibbon_finance.analytics.market import DividendSource, MarketHolding, lineage, lot_dividends
from gibbon_finance.analytics.performance import percent, xirr
from gibbon_finance.analytics.portfolio import HUNDRED
from gibbon_finance.core.event import Event
from gibbon_finance.ledger.adjustments import Adjustment
from gibbon_finance.ledger.fifo import Ledger, Lot, TakenLot
from gibbon_finance.ledger.reconcile import check_gains

ZERO = Decimal("0")
DAYS_PER_YEAR = 365
RANK_SIZE = 5

Measure = Literal["absolute", "pct", "annualised"]


@dataclass(frozen=True)
class TradeRow:
    # The sell's event_id, or the ISIN of an open position.
    id: str
    isin: str
    name: str
    # The sell date, or the date of the position's value.
    date: date
    cost: Decimal
    # The proceeds of a sell, or the market value of an open position.
    value: Decimal
    gain: Decimal
    gain_pct: Decimal | None
    # None under a year of holding time.
    annualised_pct: Decimal | None
    held_days: int
    # Our gain matches the one ING printed. None for an open position.
    verified: bool | None
    # Gross dividends while the lots were held. None when unknown: no data for the security, a
    # payout in another currency, or an uncovered sell. The three figures below then count the
    # price gain only.
    dividends: Decimal | None
    gain_with_dividends: Decimal
    gain_pct_with_dividends: Decimal | None
    annualised_pct_with_dividends: Decimal | None


@dataclass(frozen=True)
class Ranking:
    best: list[TradeRow]
    # Worst first. Never shares a row with `best`.
    worst: list[TradeRow]
    # Rows left out because they have no figure for this measure.
    unranked: int


@dataclass(frozen=True)
class Rankings:
    absolute: Ranking
    pct: Ranking
    annualised: Ranking


@dataclass(frozen=True)
class Trades:
    realised: Rankings
    open: Rankings
    realised_count: int
    # Sells with no lots to take from. They have no cost, so they are not ranked.
    excluded_uncovered: int
    # The same rows ranked with dividends. None when no row has a dividend figure.
    realised_with_dividends: Rankings | None
    open_with_dividends: Rankings | None
    # Rows whose dividends are unknown.
    realised_without_dividend_data: int
    open_without_dividend_data: int


@dataclass(frozen=True)
class DividendData:
    """What the dividends of a lot are found with."""

    adjustments: list[Adjustment] = field(default_factory=list)
    sources: list[DividendSource] = field(default_factory=list)


NO_DIVIDENDS = DividendData()


def realised_trades(
    events: list[Event], ledger: Ledger, data: DividendData = NO_DIVIDENDS
) -> tuple[list[TradeRow], int]:
    """One row per disposal that the ledger could cover, and how many it could not."""
    names = {event.event_id: event.name for event in events}
    uncovered = {item.event_id for item in ledger.uncovered}
    verified = {
        check.event_id: check.status in ("exact", "tolerance") for check in check_gains(ledger)
    }
    origins = _origins(events, data.adjustments)
    rows: list[TradeRow] = []
    for disposal in ledger.disposals:
        if disposal.event_id in uncovered:
            continue
        held = _held_days(
            [(item.date, item.cost, item.qty) for item in disposal.taken], disposal.date
        )
        annualised = None
        flows = [(item.date, -item.cost) for item in disposal.taken]
        if held >= DAYS_PER_YEAR:
            annualised = percent(xirr([*flows, (disposal.date, disposal.proceeds)]))
        gain_pct = _gain_pct(disposal.gain, disposal.cost)
        paid = _paid_to(
            data, ledger, origins, disposal.isin, disposal.taken, disposal.date, disposal.date
        )
        rows.append(
            _add_dividends(
                TradeRow(
                    id=disposal.event_id,
                    isin=disposal.isin,
                    name=names.get(disposal.event_id, disposal.isin),
                    date=disposal.date,
                    cost=disposal.cost,
                    value=disposal.proceeds,
                    gain=disposal.gain,
                    gain_pct=gain_pct,
                    annualised_pct=annualised,
                    held_days=held,
                    verified=verified[disposal.event_id],
                    dividends=None,
                    gain_with_dividends=disposal.gain,
                    gain_pct_with_dividends=gain_pct,
                    annualised_pct_with_dividends=annualised,
                ),
                flows,
                paid,
            )
        )
    return rows, len(uncovered)


def open_trades(
    holdings: list[MarketHolding],
    ledger_now: Ledger,
    events: Sequence[Event] = (),
    data: DividendData = NO_DIVIDENDS,
) -> list[TradeRow]:
    """One row per current holding with a value and a trusted cost: the lots still open, valued
    at the holding's market value. Not the position's whole history (that is its XIRR). A row is
    skipped when its lots are not the holding's: a trade after the value date (the statement
    view, or a price older than the last trade) makes the quantity or cost differ."""
    origins = _origins(events, data.adjustments)
    rows: list[TradeRow] = []
    for holding in holdings:
        position = ledger_now.positions.get(holding.isin)
        if (
            position is None
            or holding.cost is None
            or holding.market_value is None
            or holding.value_date is None
            or holding.gain is None
            or position.qty != holding.qty
            or position.cost != holding.cost
            or any(lot.date > holding.value_date for lot in position.lots)
        ):
            continue
        held = _held_days(
            [(lot.date, lot.cost, lot.qty) for lot in position.lots], holding.value_date
        )
        annualised = None
        flows = [(lot.date, -lot.cost) for lot in position.lots]
        if held >= DAYS_PER_YEAR:
            annualised = percent(xirr([*flows, (holding.value_date, holding.market_value)]))
        # The lots are counted in today's units, so every split up to now is undone.
        paid = _paid_to(
            data, ledger_now, origins, holding.isin, position.lots, holding.value_date, date.max
        )
        rows.append(
            _add_dividends(
                TradeRow(
                    id=holding.isin,
                    isin=holding.isin,
                    name=holding.name,
                    date=holding.value_date,
                    cost=holding.cost,
                    value=holding.market_value,
                    gain=holding.gain,
                    gain_pct=holding.gain_pct,
                    annualised_pct=annualised,
                    held_days=held,
                    verified=None,
                    dividends=None,
                    gain_with_dividends=holding.gain,
                    gain_pct_with_dividends=holding.gain_pct,
                    annualised_pct_with_dividends=annualised,
                ),
                flows,
                paid,
            )
        )
    return rows


def rank(
    rows: list[TradeRow], measure: Measure, n: int = RANK_SIZE, with_dividends: bool = False
) -> Ranking:
    """Sort by the measure, highest first (ties by name, then id). `best` is the first
    `min(n, ceil(count / 2))`, `worst` the last `min(n, rest)`, so no row is in both."""
    ranked = [(_figure(row, measure, with_dividends), row) for row in rows]
    ranked = [(figure, row) for figure, row in ranked if figure is not None]
    ranked.sort(key=lambda item: (item[1].name, item[1].id))
    ranked.sort(key=lambda item: item[0], reverse=True)
    ordered = [row for _, row in ranked]
    best = ordered[: min(n, math.ceil(len(ordered) / 2))]
    rest = ordered[len(best) :]
    worst = rest[::-1][: min(n, len(rest))]
    return Ranking(best=best, worst=worst, unranked=len(rows) - len(ordered))


def trades(
    events: list[Event],
    ledger_now: Ledger,
    holdings: list[MarketHolding],
    data: DividendData = NO_DIVIDENDS,
) -> Trades:
    """The realised sells and the open positions, each ranked by the three measures, on the price
    alone and with dividends. `ledger_now` is the ledger over all events, built with
    `data.adjustments`."""
    realised, excluded = realised_trades(events, ledger_now, data)
    unsold = open_trades(holdings, ledger_now, events, data)
    known = any(row.dividends is not None for row in [*realised, *unsold])
    return Trades(
        realised=_rankings(realised),
        open=_rankings(unsold),
        realised_count=len(realised),
        excluded_uncovered=excluded,
        realised_with_dividends=_rankings(realised, True) if known else None,
        open_with_dividends=_rankings(unsold, True) if known else None,
        realised_without_dividend_data=sum(row.dividends is None for row in realised),
        open_without_dividend_data=sum(row.dividends is None for row in unsold),
    )


def _rankings(rows: list[TradeRow], with_dividends: bool = False) -> Rankings:
    return Rankings(
        absolute=rank(rows, "absolute", with_dividends=with_dividends),
        pct=rank(rows, "pct", with_dividends=with_dividends),
        annualised=rank(rows, "annualised", with_dividends=with_dividends),
    )


def _figure(row: TradeRow, measure: Measure, with_dividends: bool) -> Decimal | None:
    if measure == "absolute":
        return row.gain_with_dividends if with_dividends else row.gain
    if measure == "pct":
        return row.gain_pct_with_dividends if with_dividends else row.gain_pct
    return row.annualised_pct_with_dividends if with_dividends else row.annualised_pct


def _add_dividends(
    row: TradeRow,
    cost_flows: list[tuple[date, Decimal]],
    paid: list[tuple[date, Decimal]] | None,
) -> TradeRow:
    """The row with its dividends: added to the gain, and each a flow on its ex-date for the
    yearly rate. Unchanged when they are unknown."""
    if paid is None:
        return row
    total = sum((amount for _, amount in paid), ZERO)
    gain = row.gain + total
    annualised = None
    if row.held_days >= DAYS_PER_YEAR:
        annualised = percent(xirr([*cost_flows, *paid, (row.date, row.value)]))
    return replace(
        row,
        dividends=total,
        gain_with_dividends=gain,
        gain_pct_with_dividends=_gain_pct(gain, row.cost),
        annualised_pct_with_dividends=annualised,
    )


def _origins(
    events: Sequence[Event], adjustments: list[Adjustment]
) -> dict[str, tuple[str, int | None]]:
    """The ISIN each lot was acquired under, by the lot's `source_id`, and for an opening lot its
    line in the adjustments file (None for a trade)."""
    origins: dict[str, tuple[str, int | None]] = {
        event.event_id: (event.isin, None) for event in events
    }
    for line, adjustment in enumerate(adjustments, start=1):
        origins[f"adjustment:{line}"] = (adjustment.isin, line)
    return origins


def _paid_to(
    data: DividendData,
    ledger: Ledger,
    origins: dict[str, tuple[str, int | None]],
    isin: str,
    lots: Sequence[Lot | TakenLot],
    end: date,
    qty_date: date,
) -> list[tuple[date, Decimal]] | None:
    """The dividends of the lots up to `end` (see `lot_dividends`). None when a lot's are
    unknown, or when a sell of this security was uncovered, so the quantities cannot be trusted."""
    family = lineage(data.adjustments, isin)
    if any(item.isin in family for item in ledger.uncovered):
        return None
    paid: list[tuple[date, Decimal]] = []
    for lot in lots:
        origin, after_line = origins.get(lot.source_id, (isin, None))
        flows = lot_dividends(
            data.sources, data.adjustments, origin, lot.qty, lot.date, end, qty_date, after_line
        )
        if flows is None:
            return None
        paid.extend((flow.date, flow.amount) for flow in flows)
    return paid


def _held_days(lots: list[tuple[date, Decimal, Decimal]], end: date) -> int:
    """Days from each lot to `end`, averaged by cost (by quantity if the cost is 0), rounded."""
    total_cost = sum((cost for _, cost, _ in lots), ZERO)
    weights = [(day, cost) for day, cost, _ in lots]
    if total_cost == 0:
        weights = [(day, qty) for day, _, qty in lots]
    total = sum((weight for _, weight in weights), ZERO)
    mean = sum(((end - day).days * weight for day, weight in weights), ZERO) / total
    return int(mean.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _gain_pct(gain: Decimal, cost: Decimal) -> Decimal | None:
    return None if cost == 0 else gain / cost * HUNDRED
