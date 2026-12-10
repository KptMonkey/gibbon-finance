"""Look-through exposure: how the value of some holdings splits by country or sector, from the
shares the user typed in for each fund. Exact Decimal, no rounding: the API rounds."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from gibbon_finance.analytics.market import MarketHolding
from gibbon_finance.analytics.portfolio import HUNDRED, Slice, SliceKind
from gibbon_finance.exposure.config import NO_DATA, Fund

Kind = Literal["countries", "sectors"]

OTHER = "Other"
ZERO = Decimal("0")
# Slices before `Other`. With it there are 8, one per pie colour.
TOP_N = 7


@dataclass(frozen=True)
class ExposureView:
    # The named slices, largest first, then `No data`, then `Other`.
    slices: list[Slice]
    # The oldest factsheet date among the funds used.
    oldest_as_of: date | None
    # The share of the value that has data. None without any value.
    covered_pct: Decimal | None
    # Holdings with a value and no data for this kind.
    missing_isins: list[str]


def look_through(
    holdings: Sequence[MarketHolding],
    funds: Sequence[Fund],
    kind: Kind,
    top_n: int = TOP_N,
) -> ExposureView:
    """Each holding's value times each share of its fund. What a fund does not list, and a share
    called "Other", go to `Other`. A holding whose fund has no list of this kind is `No data`.
    Names are matched without regard to case. At most `top_n` slices besides `Other`: the
    smallest named ones are added to it, `No data` never is. A holding without a value is left
    out."""
    by_isin = {fund.isin: fund for fund in funds}
    labels: dict[str, str] = {}
    named: dict[str, Decimal] = {}
    other = ZERO
    unknown = ZERO
    total = ZERO
    dates: list[date] = []
    missing: list[str] = []
    for holding in holdings:
        value = holding.market_value
        if value is None or value <= 0:
            continue
        total += value
        fund = by_isin.get(holding.isin)
        shares = [] if fund is None else getattr(fund, kind)
        if fund is None or not shares:
            unknown += value
            missing.append(holding.isin)
            continue
        dates.append(fund.as_of)
        listed = ZERO
        for share in shares:
            part = value * share.pct / HUNDRED
            listed += part
            key = share.name.casefold()
            if key == OTHER.casefold():
                other += part
            else:
                labels.setdefault(key, share.name)
                named[key] = named.get(key, ZERO) + part
        other += value - listed

    if total <= 0:
        return ExposureView([], None, None, [])
    ordered = sorted(
        ((labels[key], value) for key, value in named.items()),
        key=lambda item: (-item[1], item[0]),
    )
    room = top_n - 1 if unknown else top_n
    shown: list[tuple[str, Decimal, SliceKind]] = [
        (label, value, "item") for label, value in ordered[:room]
    ]
    other += sum((value for _, value in ordered[room:]), ZERO)
    if unknown:
        shown.append((NO_DATA, unknown, "no_data"))
    if other > 0:
        shown.append((OTHER, other, "other"))
    return ExposureView(
        slices=[Slice(label, value, value / total * HUNDRED, kind) for label, value, kind in shown],
        oldest_as_of=min(dates, default=None),
        covered_pct=(total - unknown) / total * HUNDRED,
        missing_isins=missing,
    )
