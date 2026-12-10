import datetime
from dataclasses import dataclass
from decimal import Decimal

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.ledger.fifo import trade_order


@dataclass
class CashFlow:
    date: datetime.date
    isin: str
    source_id: str
    amount: Decimal


def cash_flows(events: list[Event], adjustments: list[Adjustment]) -> list[CashFlow]:
    """Signed cash flows, before tax: buy −net_amount (fees included), sell gross_amount − fee
    (the ledger's proceeds), opening lot −cost. Sorted like the ledger (on each date the
    adjustments, then the trades in `trade_order`)."""
    # The key is (date, is a trade, the order within the day).
    tagged: list[tuple[tuple[datetime.date, bool, tuple[datetime.time, int, str]], CashFlow]] = []
    for event in events:
        if event.type == EventType.BUY:
            amount = -event.net_amount
        elif event.type == EventType.SELL:
            amount = event.gross_amount - event.fee
        else:
            continue
        flow = CashFlow(date=event.date, isin=event.isin, source_id=event.event_id, amount=amount)
        tagged.append(((event.date, True, trade_order(event)), flow))

    for line, adjustment in enumerate(adjustments, start=1):
        if adjustment.kind != AdjustmentKind.OPENING_LOT:
            continue
        assert adjustment.cost is not None
        flow = CashFlow(
            date=adjustment.date,
            isin=adjustment.isin,
            source_id=f"adjustment:{line}",
            amount=-adjustment.cost,
        )
        tagged.append(((adjustment.date, False, (datetime.time.min, 0, "")), flow))

    tagged.sort(key=lambda item: item[0])
    return [flow for _, flow in tagged]
