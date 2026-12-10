"""Figures that use market data: the current value of each position, the split of that value by
sector, region, class or currency, and an estimate of the dividends received. Exact Decimal, no
rounding: the API rounds. Reading the cache and the map is `gibbon_finance.dashboard`'s job."""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from gibbon_finance.analytics.portfolio import HUNDRED, Slice, distribution
from gibbon_finance.core.event import Event
from gibbon_finance.core.statement import Statement
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.ledger.fifo import Ledger, build_ledger
from gibbon_finance.ledger.reconcile import check_statement
from gibbon_finance.market.cache import DividendPoint, PricePoint
from gibbon_finance.market.securities import Security

EUR = "EUR"
UNCLASSIFIED = "Unclassified"

ValueSource = Literal["price", "statement"]
Attribute = Literal["sector", "region", "asset_class", "currency"]


@dataclass(frozen=True)
class MarketHolding:
    isin: str
    name: str
    qty: Decimal
    # None when the ledger cannot give a trustworthy cost (see `portfolio.holdings`).
    cost: Decimal | None
    # None when there is neither a usable price nor a statement value for this quantity.
    market_value: Decimal | None
    value_source: ValueSource | None
    value_date: date | None
    # The value the newest statement printed for this ISIN, to compare with a price.
    statement_value: Decimal | None
    gain: Decimal | None
    gain_pct: Decimal | None
    weight_pct: Decimal | None


@dataclass(frozen=True)
class DividendFlow:
    # The ex-date. The pay date is not in the cache.
    date: date
    isin: str
    # Gross, before withholding tax, in EUR.
    amount: Decimal


@dataclass(frozen=True)
class DividendSummary:
    # Gross, before withholding tax, in EUR only.
    total: Decimal
    per_year: dict[int, Decimal]
    # Dividends in another currency. They are left out of the total, not converted.
    not_converted_count: int
    # Dividends whose quantity is uncertain: a sell before the ex-date had no matching buy, so the
    # ledger may hold less than was really held. The total may then be too low.
    uncertain_count: int


def current_holdings(
    ledger_now: Ledger,
    ledger_at_statement: Ledger,
    securities: dict[str, Security],
    prices: dict[str, list[PricePoint]],
    statement: Statement,
) -> list[MarketHolding]:
    """What is held now, valued at the latest EUR price, else at the newest statement's value.

    `ledger_now` has every event, `ledger_at_statement` is built as of the statement date. A
    position the statement does not cover (bought later) and has no price gets no value but is
    still listed. A statement value is only reused when the quantity has not changed since.
    """
    statement_positions = {position.isin: position for position in statement.positions}
    quantity_ok = {
        check.isin: check.ok for check in check_statement(ledger_at_statement, statement)
    }
    uncovered = {item.isin for item in ledger_now.uncovered}
    sold_since = set(ledger_at_statement.positions) - set(ledger_now.positions)
    isins = (set(ledger_now.positions) | set(statement_positions)) - sold_since

    rows = []
    for isin in isins:
        ledger_position = ledger_now.positions.get(isin)
        printed = statement_positions.get(isin)
        if ledger_position is not None:
            qty = ledger_position.qty
            name = ledger_position.name or (printed.name if printed is not None else "")
        elif printed is not None:
            qty, name = printed.qty, printed.name
        else:
            continue
        statement_value = printed.market_value if printed is not None else None

        value: Decimal | None = None
        source: ValueSource | None = None
        value_date: date | None = None
        price = _latest_price(securities, prices, isin)
        statement_usable = (
            printed is not None and statement_value is not None and _same_quantity(qty, printed.qty)
        )
        # A price older than the statement is not newer information: the statement value wins.
        # (With a changed quantity there is no statement value, and an old price is all we have.)
        if (
            price is not None
            and price.currency == EUR
            and not (statement_usable and price.date < statement.date)
        ):
            value, source, value_date = qty * price.close, "price", price.date
        elif statement_usable:
            value, source, value_date = statement_value, "statement", statement.date

        cost = None
        if ledger_position is not None and isin not in uncovered and quantity_ok.get(isin, True):
            cost = ledger_position.cost
        gain = value - cost if value is not None and cost is not None else None
        rows.append(
            MarketHolding(
                isin=isin,
                name=name,
                qty=qty,
                cost=cost,
                market_value=value,
                value_source=source,
                value_date=value_date,
                statement_value=statement_value,
                gain=gain,
                gain_pct=gain / cost * HUNDRED if gain is not None and cost else None,
                weight_pct=None,
            )
        )

    total = sum((row.market_value for row in rows if row.market_value is not None), Decimal("0"))
    weighted = [
        replace(row, weight_pct=row.market_value / total * HUNDRED)
        if row.market_value is not None and total > 0
        else row
        for row in rows
    ]
    return sorted(
        weighted,
        key=lambda row: (row.market_value is None, -(row.market_value or Decimal("0")), row.name),
    )


def by_attribute(
    holdings: list[MarketHolding],
    securities: dict[str, Security],
    attribute: Attribute,
    top_n: int = 10,
) -> list[Slice]:
    """The value split by an attribute of the securities map. An ISIN with no row, or an empty
    cell, counts as "Unclassified". A holding without a value is left out. With more than `top_n`
    groups the smallest fold into `Other (n)`, Unclassified included."""
    totals: dict[str, Decimal] = {}
    for holding in holdings:
        if holding.market_value is None:
            continue
        security = securities.get(holding.isin)
        label = (getattr(security, attribute) if security is not None else None) or UNCLASSIFIED
        totals[label] = totals.get(label, Decimal("0")) + holding.market_value
    return [
        replace(item, kind="unclassified")
        if item.kind == "item" and item.label == UNCLASSIFIED
        else item
        for item in distribution(list(totals.items()), top_n=top_n)
    ]


@dataclass(frozen=True)
class DividendSource:
    """The dividends one row of the securities map brings."""

    # The map's key, and every ISIN it was renamed from: who these dividends are paid to.
    isin: str
    family: frozenset[str]
    points: list[DividendPoint]


def dividend_sources(
    adjustments: list[Adjustment],
    securities: dict[str, Security],
    dividends: dict[str, list[DividendPoint]],
) -> list[DividendSource]:
    """The rows with fetched dividend data (an empty list counts as data). When the map also
    keeps a row for an old ISIN with the same ticker, only the newer row is returned."""
    return [
        DividendSource(isin, frozenset(lineage(adjustments, isin)), dividends[security.ticker])
        for isin, security in securities.items()
        if security.ticker
        and security.ticker in dividends
        and not _counted_by_a_successor(adjustments, securities, isin)
    ]


def lot_dividends(
    sources: list[DividendSource],
    adjustments: list[Adjustment],
    isin: str,
    qty: Decimal,
    start: date,
    end: date,
    qty_date: date | None = None,
    after_line: int | None = None,
) -> list[DividendFlow] | None:
    """The gross dividends paid to one lot: acquired under `isin` on `start`, held until `end`,
    and `qty` units large after every split and rename up to `qty_date` (default `end`). An
    ex-date counts when `start < ex_date <= end`. The ledger applies a day's adjustments, in file
    order, before that day's trades. So a lot from a trade gets none of the adjustments of `start`,
    and a lot from an opening lot (`after_line`: its line in the adjustments file, counted from 1)
    gets those of `start` on a later line. The amounts follow the rules of
    `dividend_flows`, so the lots of a position add up to its flows. `None`, unknown rather than
    zero or too low, when no source covers an ISIN the lot was held under, or when one of its
    dividends was not paid in EUR. Every ISIN the lot was held under needs its own cover: a
    source of the old ISIN alone says nothing about the time after a rename."""
    # What changed the lot's units after it was acquired: (date, ratio, ISIN from then on).
    changes: list[tuple[date, Decimal, str]] = []
    held = isin
    names = {isin}
    for line, adjustment in sorted(enumerate(adjustments, start=1), key=lambda item: item[1].date):
        applies = start < adjustment.date or (
            adjustment.date == start and after_line is not None and line > after_line
        )
        if adjustment.isin != held or not applies or adjustment.date > (qty_date or end):
            continue
        if adjustment.kind == AdjustmentKind.SPLIT and adjustment.ratio is not None:
            changes.append((adjustment.date, adjustment.ratio, held))
        elif adjustment.kind == AdjustmentKind.ISIN_CHANGE and adjustment.new_isin is not None:
            held = adjustment.new_isin
            # Renamed on the last day, no ex-date can fall under the new ISIN any more.
            if adjustment.date < end:
                names.add(held)
            ratio = adjustment.ratio if adjustment.ratio is not None else Decimal("1")
            changes.append((adjustment.date, ratio, held))

    covered = frozenset[str]().union(*(source.family for source in sources))
    if not names <= covered:
        return None

    flows: list[DividendFlow] = []
    for source in sources:
        for dividend in source.points:
            if not start < dividend.ex_date <= end:
                continue
            # The ledger applies an adjustment before the trades of its day, so the one dated
            # on the ex-date has not happened yet.
            held, scale = isin, Decimal("1")
            for day, ratio, after in changes:
                if day < dividend.ex_date:
                    held = after
                else:
                    scale *= ratio
            if held in source.family:
                if dividend.currency != EUR:
                    return None
                # Divided last, so a ratio like 3 rounds as late as possible.
                amount = _paid(adjustments, source.family, qty, dividend) / scale
                flows.append(DividendFlow(date=dividend.ex_date, isin=source.isin, amount=amount))
    return flows


def estimated_dividends(
    events: list[Event],
    adjustments: list[Adjustment],
    securities: dict[str, Security],
    dividends: dict[str, list[DividendPoint]],
) -> DividendSummary:
    """The sum of `dividend_flows`, in total and per year."""
    return summarise_dividends(*dividend_flows(events, adjustments, securities, dividends))


def summarise_dividends(
    flows: list[DividendFlow], not_converted_count: int, uncertain_count: int
) -> DividendSummary:
    """The total and the per-year sums of the flows `dividend_flows` returned."""
    per_year: dict[int, Decimal] = {}
    for flow in flows:
        per_year[flow.date.year] = per_year.get(flow.date.year, Decimal("0")) + flow.amount

    return DividendSummary(
        total=sum(per_year.values(), Decimal("0")),
        per_year=dict(sorted(per_year.items())),
        not_converted_count=not_converted_count,
        uncertain_count=uncertain_count,
    )


def dividend_flows(
    events: list[Event],
    adjustments: list[Adjustment],
    securities: dict[str, Security],
    dividends: dict[str, list[DividendPoint]],
) -> tuple[list[DividendFlow], int, int]:
    """One flow per counted dividend, dated on the ex-date, plus `not_converted_count` and
    `uncertain_count` (see `DividendSummary`). The amount is the quantity held at the end of the
    day before the ex-date, times the amount, times the split ratios dated after the ex-date
    (Yahoo's amounts are adjusted for later splits, our quantity is not). Only EUR dividends
    count. A holding renamed by an `isin_change` keeps its earlier dividends: the quantity is
    taken across every ISIN the mapped one came from. `DividendFlow.isin` is the map's key. When
    the map also keeps a row for an old ISIN with the same ticker, only the newer row counts."""
    ledgers: dict[date, Ledger] = {}
    flows: list[DividendFlow] = []
    not_converted = 0
    uncertain = 0

    for source in dividend_sources(adjustments, securities, dividends):
        for dividend in source.points:
            if dividend.currency != EUR:
                not_converted += 1
                continue
            day_before = dividend.ex_date - timedelta(days=1)
            if day_before not in ledgers:
                ledgers[day_before] = build_ledger(events, adjustments, as_of=day_before)
            ledger = ledgers[day_before]
            family = source.family
            if any(item.isin in family for item in ledger.uncovered):
                uncertain += 1
            qty = sum(
                (ledger.positions[item].qty for item in family if item in ledger.positions),
                Decimal("0"),
            )
            if qty == 0:
                continue
            amount = _paid(adjustments, family, qty, dividend)
            flows.append(DividendFlow(date=dividend.ex_date, isin=source.isin, amount=amount))

    return flows, not_converted, uncertain


def isins_without_dividend_data(
    events: list[Event],
    adjustments: list[Adjustment],
    securities: dict[str, Security],
    dividends: dict[str, list[DividendPoint]],
    isins: frozenset[str] | None = None,
) -> int:
    """How many ISINs in the events or the opening lots have no usable dividend data, counting
    renames: no map row with a ticker, or a ticker whose dividends are not in `dividends`
    (not fetched). Their dividends are missing, so a dividend figure is too low. A rename of a
    covered ISIN to one without data counts too, though nothing was traded under the new one.
    With `isins`, only those are counted."""
    covered: set[str] = set()
    for isin, security in securities.items():
        if security.ticker and security.ticker in dividends:
            covered |= lineage(adjustments, isin)
    held = {event.isin for event in events}
    held |= {
        adjustment.isin
        for adjustment in adjustments
        if adjustment.kind == AdjustmentKind.OPENING_LOT
    }
    # An uncovered old ISIN is counted once already, so only a covered one passes on.
    for adjustment in sorted(adjustments, key=lambda item: item.date):
        if (
            adjustment.kind == AdjustmentKind.ISIN_CHANGE
            and adjustment.new_isin is not None
            and adjustment.isin in held & covered
        ):
            held.add(adjustment.new_isin)
    if isins is not None:
        held &= isins
    return len(held - covered)


def _latest_price(
    securities: dict[str, Security], prices: dict[str, list[PricePoint]], isin: str
) -> PricePoint | None:
    security = securities.get(isin)
    points = prices.get(security.ticker, []) if security is not None and security.ticker else []
    return max(points, key=lambda point: point.date, default=None)


def _same_quantity(ours: Decimal, printed: Decimal) -> bool:
    """Reconcile's rule: equal after rounding ours to the printed precision."""
    exponent = printed.as_tuple().exponent
    assert isinstance(exponent, int)
    return ours.quantize(Decimal(10) ** exponent, rounding=ROUND_HALF_UP) == printed


def lineage(adjustments: list[Adjustment], isin: str) -> set[str]:
    """The ISIN and every ISIN it was renamed from, however many renames back."""
    family = {isin}
    grown = True
    while grown:
        grown = False
        for adjustment in adjustments:
            if (
                adjustment.kind == AdjustmentKind.ISIN_CHANGE
                and adjustment.new_isin in family
                and adjustment.isin not in family
            ):
                family.add(adjustment.isin)
                grown = True
    return family


def _counted_by_a_successor(
    adjustments: list[Adjustment], securities: dict[str, Security], isin: str
) -> bool:
    """Whether a row for a later ISIN of the same security has the same ticker. Its lineage
    includes `isin`, so counting both would pay one dividend twice."""
    family = lineage(adjustments, isin)
    return any(
        other not in family
        and security.ticker == securities[isin].ticker
        and isin in lineage(adjustments, other)
        for other, security in securities.items()
    )


def _paid(
    adjustments: list[Adjustment], family: frozenset[str], qty: Decimal, dividend: DividendPoint
) -> Decimal:
    """What `qty` units, counted as held on the ex-date, were paid."""
    return qty * dividend.amount * _split_factor(adjustments, family, dividend)


def _split_factor(
    adjustments: list[Adjustment], family: frozenset[str], dividend: DividendPoint
) -> Decimal:
    factor = Decimal("1")
    for adjustment in adjustments:
        if (
            adjustment.kind == AdjustmentKind.SPLIT
            and adjustment.isin in family
            and adjustment.date > dividend.ex_date
            and adjustment.ratio is not None
        ):
            factor *= adjustment.ratio
    return factor
