"""Portfolio figures from statements and the ledger. Exact Decimal, no rounding: the API rounds."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from gibbon_finance.core.event import Event
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.ledger.adjustments import Adjustment
from gibbon_finance.ledger.cashflows import cash_flows
from gibbon_finance.ledger.fifo import Ledger, LedgerAt, ledger_cache
from gibbon_finance.ledger.reconcile import check_statement

HUNDRED = Decimal("100")


@dataclass(frozen=True)
class ValuePoint:
    date: date
    market_value: Decimal
    # None when the ledger cannot give a trustworthy cost on that date (see `trusted_cost`).
    cost: Decimal | None


@dataclass(frozen=True)
class ValueHistory:
    points: list[ValuePoint]
    # Statements left out because a position printed no market value.
    skipped: int


@dataclass(frozen=True)
class Holding:
    isin: str
    name: str
    qty: Decimal
    # None when the ledger cannot give a trustworthy cost: an uncovered sell for this ISIN, or the
    # ledger quantity differs from the statement's printed quantity.
    cost: Decimal | None
    market_value: Decimal | None
    gain: Decimal | None
    gain_pct: Decimal | None
    weight_pct: Decimal | None


# What a slice stands for, so the UI never has to read a label. `item` is a row of its own.
SliceKind = Literal["item", "unclassified", "other", "no_data"]


@dataclass(frozen=True)
class Slice:
    label: str
    value: Decimal
    weight_pct: Decimal
    kind: SliceKind = "item"
    # How many rows an `other` slice of `distribution` holds. None for every other slice.
    count: int | None = None


def _in_scope(isin: str, isins: frozenset[str] | None) -> bool:
    return isins is None or isin in isins


def _positions(statement: Statement, isins: frozenset[str] | None) -> list[StatementPosition]:
    return [position for position in statement.positions if _in_scope(position.isin, isins)]


def is_complete(statement: Statement, isins: frozenset[str] | None = None) -> bool:
    """True when every position (of `isins`) prints a market value, so they can be summed."""
    return all(position.market_value is not None for position in _positions(statement, isins))


def trusted_cost(
    ledger_at_date: Ledger, statement: Statement, isins: frozenset[str] | None = None
) -> Decimal | None:
    """The open-lot cost of the ledger, or None when it cannot be trusted: a sell has no lots to
    consume, or the ledger and the statement disagree on a quantity (reconcile's rule, at the
    printed precision). A cost that is too low would show a gain that is too high. With `isins`,
    the cost and both checks cover those ISINs only."""
    if any(_in_scope(item.isin, isins) for item in ledger_at_date.uncovered):
        return None
    checks = check_statement(ledger_at_date, statement)
    if not all(check.ok for check in checks if _in_scope(check.isin, isins)):
        return None
    return sum(
        (p.cost for isin, p in ledger_at_date.positions.items() if _in_scope(isin, isins)),
        Decimal("0"),
    )


def value_history(
    events: list[Event],
    adjustments: list[Adjustment],
    statements: list[Statement],
    isins: frozenset[str] | None = None,
    ledger_at: LedgerAt | None = None,
) -> ValueHistory:
    """One point per complete statement: the printed market value, and the trusted cost of the
    ledger on that date (None when it cannot be trusted). An incomplete statement is skipped.

    With `isins` the points cover that scope only: its positions must have values, and a
    statement before the scope's first cash flow is neither a point nor a skip. `ledger_at` must
    be of the same events and adjustments; a caller passes one to replay each date once."""
    ledger_at = ledger_at or ledger_cache(events, adjustments)
    first_flow = None
    if isins is not None:
        days = [flow.date for flow in cash_flows(events, adjustments) if flow.isin in isins]
        first_flow = min(days, default=None)
        if first_flow is None:
            return ValueHistory(points=[], skipped=0)
    points: list[ValuePoint] = []
    skipped = 0
    for statement in sorted(statements, key=lambda item: item.date):
        if first_flow is not None and statement.date < first_flow:
            continue
        if not is_complete(statement, isins):
            skipped += 1
            continue
        ledger = ledger_at(statement.date)
        points.append(
            ValuePoint(
                date=statement.date,
                market_value=sum(
                    (
                        p.market_value
                        for p in _positions(statement, isins)
                        if p.market_value is not None
                    ),
                    Decimal("0"),
                ),
                cost=trusted_cost(ledger, statement, isins),
            )
        )
    return ValueHistory(points=points, skipped=skipped)


def holdings(statement: Statement, ledger_at_date: Ledger) -> list[Holding]:
    """The statement's positions with cost and gain from the ledger, largest value first."""
    uncovered_isins = {item.isin for item in ledger_at_date.uncovered}
    quantity_ok = {check.isin: check.ok for check in check_statement(ledger_at_date, statement)}
    total = sum(
        (p.market_value for p in statement.positions if p.market_value is not None), Decimal("0")
    )

    result = []
    for position in statement.positions:
        value = position.market_value
        ledger_position = ledger_at_date.positions.get(position.isin)
        cost = None
        if (
            ledger_position is not None
            and position.isin not in uncovered_isins
            and quantity_ok.get(position.isin, False)
        ):
            cost = ledger_position.cost
        gain = value - cost if value is not None and cost is not None else None
        gain_pct = gain / cost * HUNDRED if gain is not None and cost else None
        weight = value / total * HUNDRED if value is not None and total > 0 else None
        result.append(
            Holding(
                isin=position.isin,
                name=position.name,
                qty=position.qty,
                cost=cost,
                market_value=value,
                gain=gain,
                gain_pct=gain_pct,
                weight_pct=weight,
            )
        )
    # Values first, largest on top; a position without a value goes last.
    return sorted(
        result, key=lambda h: (h.market_value is None, -(h.market_value or Decimal("0")), h.name)
    )


def distribution(rows: list[tuple[str, Decimal]], top_n: int = 10) -> list[Slice]:
    """The top_n rows by value and one `Other (n)` row for the rest. Weights are of the total."""
    total = sum((value for _, value in rows), Decimal("0"))
    if total <= 0:
        return []
    ordered = sorted(rows, key=lambda row: (-row[1], row[0]))
    shown, rest = ordered[:top_n], ordered[top_n:]
    slices = [Slice(label, value, value / total * HUNDRED) for label, value in shown]
    if rest:
        other = sum((value for _, value in rest), Decimal("0"))
        slices.append(
            Slice(f"Other ({len(rest)})", other, other / total * HUNDRED, "other", len(rest))
        )
    return slices


def realised_total(ledger: Ledger) -> Decimal | None:
    """The sum of every disposal's gain, before tax. None when a sell is uncovered: its cost is
    missing, so the total would be too high."""
    if ledger.uncovered:
        return None
    return sum((disposal.gain for disposal in ledger.disposals), Decimal("0"))
