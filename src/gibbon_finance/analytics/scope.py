"""The scopes the returns can be asked for: the whole depot, the depot without single stocks, and
each strategy. A scope is a set of ISINs; the figures are the usual ones on filtered inputs."""

from dataclasses import dataclass
from typing import Literal

from gibbon_finance.analytics.market import lineage
from gibbon_finance.core.event import Event
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.market.securities import Security
from gibbon_finance.strategies.config import Strategy

ScopeKind = Literal["depot", "no_stocks", "strategy"]

DEPOT = "depot"
NO_STOCKS = "no-stocks"
STRATEGY_PREFIX = "strategy:"
# The asset class in securities.csv that "without single stocks" leaves out.
STOCK = "Stock"


@dataclass(frozen=True)
class Scope:
    id: str
    kind: ScopeKind
    label: str
    # None is everything: the whole depot.
    isins: frozenset[str] | None
    # ISINs kept in "without single stocks" because nothing says what they are.
    unclassified_count: int = 0


def known_isins(events: list[Event], adjustments: list[Adjustment]) -> frozenset[str]:
    """Every ISIN the history names: traded, entered as a lot, or renamed to or from."""
    isins = {event.isin for event in events}
    for adjustment in adjustments:
        if adjustment.kind != AdjustmentKind.SPLIT:
            isins.add(adjustment.isin)
        if adjustment.new_isin is not None:
            isins.add(adjustment.new_isin)
    return frozenset(isins)


def scopes(
    strategies: list[Strategy],
    securities: dict[str, Security],
    adjustments: list[Adjustment],
    known: frozenset[str],
) -> list[Scope]:
    """The whole depot, without single stocks, then one per strategy.

    A map row also speaks for the ISINs it was renamed from, so a renamed stock stays a stock
    and a renamed member keeps its history."""
    stocks: set[str] = set()
    classified: set[str] = set()
    for isin, security in securities.items():
        if security.asset_class:
            family = lineage(adjustments, isin)
            classified |= family
            if security.asset_class == STOCK:
                stocks |= family

    result = [
        Scope(DEPOT, "depot", "Whole depot", None),
        Scope(
            NO_STOCKS,
            "no_stocks",
            "Without single stocks",
            frozenset(known - stocks),
            unclassified_count=len(known - classified),
        ),
    ]
    for strategy in strategies:
        members: set[str] = set()
        for member in strategy.members:
            members |= lineage(adjustments, member.isin)
        result.append(
            Scope(STRATEGY_PREFIX + strategy.id, "strategy", strategy.name, frozenset(members))
        )
    return result
