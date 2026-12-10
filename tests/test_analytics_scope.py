from datetime import date

from gibbon_finance.analytics.scope import known_isins, scopes
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.market.securities import Security
from gibbon_finance.strategies.config import Member, Strategy

ETF = "XX0DEMOETFA1"
STOCK = "XX0DEMOSTCK2"
OLD_STOCK = "XX0DEMOSTCK3"
OLD_ETF = "XX0DEMOETFA4"
UNMAPPED = "XX0DEMONONE5"
NO_CLASS = "XX0DEMOEMTY6"

SECURITIES = {
    ETF: Security(isin=ETF, asset_class="ETF"),
    STOCK: Security(isin=STOCK, asset_class="Stock"),
    NO_CLASS: Security(isin=NO_CLASS),
}


def rename(old: str, new: str) -> Adjustment:
    return Adjustment(
        kind=AdjustmentKind.ISIN_CHANGE, date=date(2023, 1, 1), isin=old, new_isin=new, note="n"
    )


RENAMES = [rename(OLD_STOCK, STOCK), rename(OLD_ETF, ETF)]
KNOWN = frozenset({ETF, STOCK, OLD_STOCK, OLD_ETF, UNMAPPED, NO_CLASS})


def test_known_isins_include_both_sides_of_a_rename_and_the_opening_lots() -> None:
    lot = Adjustment(
        kind=AdjustmentKind.OPENING_LOT,
        date=date(2020, 1, 1),
        isin=UNMAPPED,
        qty="1",
        cost="1",
        note="n",
    )

    assert known_isins([], [lot, *RENAMES]) == frozenset(KNOWN - {NO_CLASS})


def test_depot_then_without_stocks_then_each_strategy() -> None:
    strategy = Strategy(id="core", name="Core", members=[Member(isin=ETF, target_pct="100")])

    depot, no_stocks, core = scopes([strategy], SECURITIES, RENAMES, KNOWN)

    assert (depot.id, depot.kind, depot.isins) == ("depot", "depot", None)
    # A renamed stock stays a stock. What nothing classifies stays in, and is counted.
    assert no_stocks.isins == frozenset({ETF, OLD_ETF, UNMAPPED, NO_CLASS})
    assert no_stocks.unclassified_count == 2
    assert (core.id, core.kind, core.label) == ("strategy:core", "strategy", "Core")
    # A member keeps the history under its old ISIN.
    assert core.isins == frozenset({ETF, OLD_ETF})


def test_without_strategies_there_are_two_scopes() -> None:
    assert [item.id for item in scopes([], {}, [], frozenset())] == ["depot", "no-stocks"]
