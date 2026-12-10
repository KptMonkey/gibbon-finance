from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from gibbon_finance.core.statement import Statement
from gibbon_finance.ledger.fifo import Ledger

GainStatus = Literal["exact", "tolerance", "mismatch", "no_ing_figure"]


@dataclass
class GainCheck:
    event_id: str
    isin: str
    ours: Decimal
    ing: Decimal | None
    status: GainStatus
    qty: Decimal
    # The cost ING's figure implies for the whole sale: proceeds − gain_ing. None without a figure.
    ing_cost: Decimal | None


@dataclass
class PositionCheck:
    isin: str
    ours: Decimal
    statement: Decimal | None
    ok: bool


def check_gains(ledger: Ledger) -> list[GainCheck]:
    """Compare each disposal's gain against ING's printed Differenzmethode figure."""
    checks = []
    for disposal in ledger.disposals:
        ours = disposal.gain.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ing = disposal.gain_ing
        if ing is None:
            status: GainStatus = "no_ing_figure"
        elif ours == ing:
            status = "exact"
        else:
            tolerance = Decimal("0.01") * len(disposal.taken)
            status = "tolerance" if abs(ours - ing) <= tolerance else "mismatch"
        checks.append(
            GainCheck(
                event_id=disposal.event_id,
                isin=disposal.isin,
                ours=ours,
                ing=ing,
                status=status,
                qty=disposal.qty,
                ing_cost=disposal.proceeds - ing if ing is not None else None,
            )
        )
    return checks


def check_statement(ledger_at_date: Ledger, statement: Statement) -> list[PositionCheck]:
    """Compare our open quantity per ISIN against the statement's printed quantity."""
    our_qty = {isin: position.qty for isin, position in ledger_at_date.positions.items()}
    statement_qty = {position.isin: position.qty for position in statement.positions}

    checks = []
    for isin in sorted(set(our_qty) | set(statement_qty)):
        ours = our_qty.get(isin, Decimal("0"))
        printed = statement_qty.get(isin)
        if printed is None:
            checks.append(PositionCheck(isin=isin, ours=ours, statement=None, ok=False))
            continue
        if isin not in our_qty:
            checks.append(PositionCheck(isin=isin, ours=Decimal("0"), statement=printed, ok=False))
            continue
        exponent = printed.as_tuple().exponent
        assert isinstance(exponent, int)
        rounded_ours = ours.quantize(Decimal(10) ** exponent, rounding=ROUND_HALF_UP)
        checks.append(
            PositionCheck(isin=isin, ours=ours, statement=printed, ok=rounded_ours == printed)
        )
    return checks
