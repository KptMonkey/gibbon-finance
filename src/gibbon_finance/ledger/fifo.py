import datetime
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from functools import cache

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind


class LedgerError(Exception):
    """An event cannot enter the ledger. Names the event_id."""


@dataclass
class Lot:
    isin: str
    source_id: str
    date: datetime.date
    qty: Decimal
    cost: Decimal


@dataclass
class TakenLot:
    source_id: str
    date: datetime.date
    qty: Decimal
    cost: Decimal


@dataclass
class Disposal:
    event_id: str
    date: datetime.date
    isin: str
    qty: Decimal
    proceeds: Decimal
    cost: Decimal
    taken: list[TakenLot]
    gain_ing: Decimal | None

    @property
    def gain(self) -> Decimal:
        return self.proceeds - self.cost


@dataclass
class Uncovered:
    event_id: str
    isin: str
    missing_qty: Decimal


@dataclass
class Position:
    isin: str
    name: str
    qty: Decimal
    cost: Decimal
    lots: list[Lot]


@dataclass
class Ledger:
    positions: dict[str, Position]
    disposals: list[Disposal]
    uncovered: list[Uncovered]


@dataclass
class _Step:
    date: datetime.date
    rank: int
    sort_key: str
    event: Event | None = None
    adjustment: Adjustment | None = None
    line: int = 0
    time: datetime.time = datetime.time.min


def trade_order(event: Event) -> tuple[datetime.time, int, str]:
    """The order of the trades of one day: execution time, then buys before sells, then
    event_id. A trade without a time sorts at midnight. Shared with `cash_flows`."""
    event_time = event.time if event.time is not None else datetime.time.min
    return event_time, 1 if event.type == EventType.BUY else 2, event.event_id


def build_ledger(
    events: list[Event], adjustments: list[Adjustment], as_of: datetime.date | None = None
) -> Ledger:
    """Build the FIFO ledger. Pure: no I/O, no rounding. Raises LedgerError for a dividend
    event or a non-EUR event."""
    steps: list[_Step] = []
    for event in events:
        if event.type == EventType.DIVIDEND:
            raise LedgerError(f"Dividend event not supported: {event.event_id}")
        if event.currency != "EUR":
            raise LedgerError(f"Non-EUR event: {event.event_id}")
        if as_of is not None and event.date > as_of:
            continue
        event_time, rank, event_id = trade_order(event)
        steps.append(
            _Step(date=event.date, rank=rank, sort_key=event_id, event=event, time=event_time)
        )

    for line, adjustment in enumerate(adjustments, start=1):
        if as_of is not None and adjustment.date > as_of:
            continue
        steps.append(
            _Step(date=adjustment.date, rank=0, sort_key="", adjustment=adjustment, line=line)
        )

    # Same day: adjustments first, then execution time, then buys before sells, then event_id.
    steps.sort(
        key=lambda step: (step.date, step.adjustment is None, step.time, step.rank, step.sort_key)
    )

    lots_by_isin: dict[str, list[Lot]] = {}
    latest_name: dict[str, str] = {}
    disposals: list[Disposal] = []
    uncovered: list[Uncovered] = []

    for step in steps:
        if step.event is not None:
            _apply_event(step.event, lots_by_isin, latest_name, disposals, uncovered)
        else:
            assert step.adjustment is not None
            _apply_adjustment(step.adjustment, step.line, lots_by_isin)

    positions: dict[str, Position] = {}
    for isin, lots in lots_by_isin.items():
        qty = sum((lot.qty for lot in lots), Decimal("0"))
        if qty <= 0:
            continue
        cost = sum((lot.cost for lot in lots), Decimal("0"))
        positions[isin] = Position(
            isin=isin, name=latest_name.get(isin, ""), qty=qty, cost=cost, lots=list(lots)
        )

    return Ledger(positions=positions, disposals=disposals, uncovered=uncovered)


# `build_ledger` for fixed events and adjustments, by date; None is everything.
LedgerAt = Callable[[datetime.date | None], Ledger]


def ledger_cache(events: list[Event], adjustments: list[Adjustment]) -> LedgerAt:
    """A `LedgerAt` that replays each date once. Its ledgers are shared: read, do not change."""

    @cache
    def ledger_at(as_of: datetime.date | None) -> Ledger:
        return build_ledger(events, adjustments, as_of=as_of)

    return ledger_at


def consume(lots: list[Lot], qty: Decimal) -> tuple[list[TakenLot], Decimal]:
    """Take `qty` units from the front of `lots`, changing them: the first-in-first-out rule of a
    sale. Returns what was taken and the quantity that no lot covers."""
    taken: list[TakenLot] = []
    remaining = qty
    while remaining > 0 and lots:
        lot = lots[0]
        take_qty = min(remaining, lot.qty)
        # Full-lot consumption takes the exact remaining cost; multiplying then dividing by
        # the same qty can round at 28 significant digits and lose a cent of precision.
        taken_cost = lot.cost if take_qty == lot.qty else lot.cost * take_qty / lot.qty
        lot.cost -= taken_cost
        lot.qty -= take_qty
        taken.append(
            TakenLot(source_id=lot.source_id, date=lot.date, qty=take_qty, cost=taken_cost)
        )
        remaining -= take_qty
        if lot.qty == 0:
            lots.pop(0)
    return taken, remaining


def _apply_event(
    event: Event,
    lots_by_isin: dict[str, list[Lot]],
    latest_name: dict[str, str],
    disposals: list[Disposal],
    uncovered: list[Uncovered],
) -> None:
    latest_name[event.isin] = event.name
    if event.type == EventType.BUY:
        lots_by_isin.setdefault(event.isin, []).append(
            Lot(
                isin=event.isin,
                source_id=event.event_id,
                date=event.date,
                qty=event.qty,
                cost=event.net_amount,
            )
        )
        return

    taken, remaining = consume(lots_by_isin.setdefault(event.isin, []), event.qty)
    total_cost = sum((item.cost for item in taken), Decimal("0"))

    if remaining > 0:
        uncovered.append(Uncovered(event_id=event.event_id, isin=event.isin, missing_qty=remaining))

    disposals.append(
        Disposal(
            event_id=event.event_id,
            date=event.date,
            isin=event.isin,
            qty=event.qty,
            proceeds=event.gross_amount - event.fee,
            cost=total_cost,
            taken=taken,
            gain_ing=event.realized_gain_ing,
        )
    )


def _apply_adjustment(
    adjustment: Adjustment, line: int, lots_by_isin: dict[str, list[Lot]]
) -> None:
    if adjustment.kind == AdjustmentKind.OPENING_LOT:
        assert adjustment.qty is not None and adjustment.cost is not None
        lots_by_isin.setdefault(adjustment.isin, []).append(
            Lot(
                isin=adjustment.isin,
                source_id=f"adjustment:{line}",
                date=adjustment.date,
                qty=adjustment.qty,
                cost=adjustment.cost,
            )
        )
    elif adjustment.kind == AdjustmentKind.SPLIT:
        assert adjustment.ratio is not None
        for lot in lots_by_isin.get(adjustment.isin, []):
            lot.qty *= adjustment.ratio
    elif adjustment.kind == AdjustmentKind.ISIN_CHANGE:
        assert adjustment.new_isin is not None
        ratio = adjustment.ratio if adjustment.ratio is not None else Decimal("1")
        moved = lots_by_isin.pop(adjustment.isin, [])
        for lot in moved:
            lot.isin = adjustment.new_isin
            lot.qty *= ratio
        # The destination may already hold lots. Sorting keeps FIFO in acquisition order;
        # the stable sort puts the existing lots first when dates are equal.
        destination = lots_by_isin.get(adjustment.new_isin, [])
        lots_by_isin[adjustment.new_isin] = sorted(destination + moved, key=lambda lot: lot.date)
