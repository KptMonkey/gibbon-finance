"""A strategy against its target weights, and the trades that would bring it back.

Exact Decimal. Only a plan's trades are rounded, to whole cents, so that they add up to the money
they move; everything else is rounded by the API. Estimates before fees and tax.
"""

from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Literal

from gibbon_finance.analytics.market import MarketHolding
from gibbon_finance.analytics.portfolio import HUNDRED
from gibbon_finance.ledger.fifo import Ledger, consume
from gibbon_finance.strategies.config import Strategy

ZERO = Decimal(0)
CENT = Decimal("0.01")

UnavailableCode = Literal["no_value", "empty"]
Side = Literal["buy", "sell", "hold"]


@dataclass(frozen=True)
class MemberStatus:
    isin: str
    name: str
    # None when the member is held but has no value; 0 when it is not held.
    value: Decimal | None
    target_pct: Decimal
    # None when the strategy is unavailable.
    actual_pct: Decimal | None
    deviation_pp: Decimal | None
    outside_band: bool
    # For the estimated gain of a sale.
    qty: Decimal
    cost_known: bool


@dataclass(frozen=True)
class StrategyStatus:
    # The value of the members that have one.
    total: Decimal
    band_pp: Decimal
    members: list[MemberStatus]
    needs_rebalancing: bool
    # `no_value`: a held member has no value, and 0 would fake an underweight. `empty`: nothing
    # is held.
    unavailable: UnavailableCode | None


@dataclass(frozen=True)
class Trade:
    isin: str
    name: str
    side: Side
    # Never negative; `side` gives the direction.
    amount: Decimal
    # The member's share after all trades of the plan.
    after_pct: Decimal
    # Only on a sell with a trusted cost: proceeds minus the FIFO cost, before fees and tax.
    realised_gain: Decimal | None


@dataclass(frozen=True)
class Plan:
    trades: list[Trade]
    # The sum of the buys and of the sells.
    cash_in: Decimal
    cash_out: Decimal


def status(
    strategy: Strategy, holdings: list[MarketHolding], names: dict[str, str] | None = None
) -> StrategyStatus:
    """Each member's share against its target. `names` names the members that are not held."""
    rows = {row.isin: row for row in holdings}
    values: dict[str, Decimal | None] = {}
    for member in strategy.members:
        row = rows.get(member.isin)
        values[member.isin] = ZERO if row is None else row.market_value
    total = sum((value for value in values.values() if value is not None), ZERO)

    unavailable: UnavailableCode | None = None
    if any(value is None for value in values.values()):
        unavailable = "no_value"
    elif total <= 0:
        unavailable = "empty"

    members = []
    for member in strategy.members:
        row = rows.get(member.isin)
        value = values[member.isin]
        actual = deviation = None
        outside = False
        if unavailable is None:
            assert value is not None
            actual = value * HUNDRED / total
            deviation = actual - member.target_pct
            # Cross-multiplied, so a share exactly on the edge of the band is inside.
            gap = abs(value * HUNDRED - member.target_pct * total)
            outside = gap > strategy.band_pp * total
        members.append(
            MemberStatus(
                isin=member.isin,
                name=row.name if row is not None else (names or {}).get(member.isin, member.isin),
                value=value,
                target_pct=member.target_pct,
                actual_pct=actual,
                deviation_pp=deviation,
                outside_band=outside,
                qty=row.qty if row is not None else ZERO,
                cost_known=row is not None and row.cost is not None,
            )
        )
    return StrategyStatus(
        total=total,
        band_pp=strategy.band_pp,
        members=members,
        needs_rebalancing=any(member.outside_band for member in members),
        unavailable=unavailable,
    )


def _values(current: StrategyStatus) -> list[Decimal]:
    if current.unavailable is not None:
        raise ValueError(f"No plan for an unavailable strategy: {current.unavailable}")
    return [member.value for member in current.members if member.value is not None]


def _deficits(current: StrategyStatus, amount: Decimal) -> list[Decimal]:
    """How far each member is below its target of the value after adding `amount`."""
    after = current.total + amount
    return [
        max(member.target_pct * after / HUNDRED - value, ZERO)
        for member, value in zip(current.members, _values(current), strict=True)
    ]


def _whole_cents(changes: list[Decimal], total: Decimal) -> list[Decimal]:
    """`changes` in whole cents that add up to `total`, itself in whole cents: each is rounded
    down, then the cents left over go to the largest remainders."""
    rounded = [change.quantize(CENT, rounding=ROUND_FLOOR) for change in changes]
    left = int(((total - sum(rounded, ZERO)) / CENT).to_integral_value())
    by_remainder = sorted(range(len(changes)), key=lambda i: rounded[i] - changes[i])
    for i in by_remainder[:left]:
        rounded[i] += CENT
    return rounded


def _buys(current: StrategyStatus, amount: Decimal) -> list[Decimal]:
    deficits = _deficits(current, amount)
    lacking = sum(deficits, ZERO)
    return _whole_cents(
        [amount * deficit / lacking if lacking else ZERO for deficit in deficits], amount
    )


def buy_plan(current: StrategyStatus, amount: Decimal) -> Plan:
    """Invest `amount` without selling: split it over the underweight members in proportion to
    what they lack of their target after the purchase. The gaps always add up to at least
    `amount`, so no money is left over. The amount is taken to the cent."""
    amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    buys = _buys(current, amount)
    return _plan(current, buys, amount, [None] * len(buys))


def _inside_after_buying(current: StrategyStatus, amount: Decimal) -> bool:
    after = current.total + amount
    return all(
        abs((value + buy) * HUNDRED - member.target_pct * after) <= current.band_pp * after
        for member, value, buy in zip(
            current.members, _values(current), _buys(current, amount), strict=True
        )
    )


def cash_needed(current: StrategyStatus) -> tuple[Decimal, Decimal]:
    """`(to_band, exact)`: how much buying alone needs. `exact` puts every member on its target
    (the most overweight one gets nothing). `to_band` is a whole-cent amount that lands every
    member inside the band while one cent less does not; 0 when already inside."""
    values = _values(current)
    exact = max(
        value * HUNDRED / member.target_pct
        for member, value in zip(current.members, values, strict=True)
    )
    exact = max(exact - current.total, ZERO)
    if not current.needs_rebalancing:
        return ZERO, exact
    # Bisection over cents: `low` is outside the band, `high` inside.
    low, high = 0, int((exact * HUNDRED).to_integral_value(rounding=ROUND_CEILING))
    while high - low > 1:
        middle = (low + high) // 2
        if _inside_after_buying(current, Decimal(middle) / HUNDRED):
            high = middle
        else:
            low = middle
    return Decimal(high) / HUNDRED, exact


def sell_plan(current: StrategyStatus, ledger_now: Ledger, amount: Decimal = ZERO) -> Plan:
    """Put every member on its target by buying and selling, adding `amount` of new money. Each
    sale carries its estimated realised gain: the oldest lots first, at the holding's value per
    unit. The amount is taken to the cent."""
    values = _values(current)
    amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    after = current.total + amount
    changes = _whole_cents(
        [
            member.target_pct * after / HUNDRED - value
            for member, value in zip(current.members, values, strict=True)
        ],
        amount,
    )
    gains = [
        _gain(member, ledger_now, -change) if change < 0 else None
        for member, change in zip(current.members, changes, strict=True)
    ]
    return _plan(current, changes, amount, gains)


def _gain(member: MemberStatus, ledger_now: Ledger, proceeds: Decimal) -> Decimal | None:
    position = ledger_now.positions.get(member.isin)
    if position is None or not member.cost_known or not member.value:
        return None
    # On copies: `consume` changes the lots it takes from.
    lots = [replace(lot) for lot in position.lots]
    taken, missing = consume(lots, proceeds * member.qty / member.value)
    if missing > 0:
        return None
    return proceeds - sum((item.cost for item in taken), ZERO)


def _plan(
    current: StrategyStatus,
    changes: list[Decimal],
    amount: Decimal,
    gains: list[Decimal | None],
) -> Plan:
    """The plan of the signed `changes` per member (a purchase is positive)."""
    after = current.total + amount
    trades = [
        Trade(
            isin=member.isin,
            name=member.name,
            side="buy" if change > 0 else "sell" if change < 0 else "hold",
            amount=abs(change),
            after_pct=(value + change) * HUNDRED / after,
            realised_gain=gain,
        )
        for member, value, change, gain in zip(
            current.members, _values(current), changes, gains, strict=True
        )
    ]
    return Plan(
        trades=trades,
        cash_in=sum((change for change in changes if change > 0), ZERO),
        cash_out=sum((-change for change in changes if change < 0), ZERO),
    )
