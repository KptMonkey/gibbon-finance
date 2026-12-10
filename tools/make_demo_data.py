"""Write the synthetic demo data set: made-up securities, trades, adjustments and statements.

Usage: python tools/make_demo_data.py OUT_DIR   (just demo-data writes tests/fixtures/demo)

Nothing here comes from real data. The output has the same layout as the real data folder:
events.csv, adjustments.csv, securities.csv, benchmarks.csv, goal.json, goal-images/*.png,
strategies.json, exposure.json, market/ (a price cache) and raw/ing/auszug/*.json. A fixed seed
makes the output repeatable.
Realised gains and statement quantities come from our own build_ledger, so the set reconciles.
That proves nothing about correctness; it only feeds the UI and offline tests.
"""

import csv
import datetime as dt
import random
import struct
import sys
import zlib
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.statement import Statement, StatementPosition
from gibbon_finance.exposure.config import parse_exposure, write_exposure
from gibbon_finance.goals.config import Goal, write_goal
from gibbon_finance.goals.images import prune
from gibbon_finance.ledger.adjustments import COLUMNS, Adjustment
from gibbon_finance.ledger.fifo import build_ledger
from gibbon_finance.market.benchmarks import COLUMNS as BENCHMARK_COLUMNS
from gibbon_finance.market.cache import DividendPoint, PricePoint, TickerData, write_ticker
from gibbon_finance.market.securities import Security as MapRow
from gibbon_finance.market.securities import write_securities
from gibbon_finance.reconcile import run
from gibbon_finance.store import write_events
from gibbon_finance.strategies.config import parse_strategies, write_strategies

SEED = 20260101
CENT = Decimal("0.01")
SPLIT_DATE = dt.date(2023, 6, 15)
SPLIT_RATIO = 4
ORDER_FEE = Decimal("4.90")
FIRST_MONTH = (2021, 1)
LAST_MONTH_INDEX = 68  # 2026-09, the month of the last statement


@dataclass(frozen=True)
class Security:
    isin: str
    name: str
    start: float  # price in 2021-01 (split-adjusted)
    end: float  # price in 2026-09 (split-adjusted)


SECURITIES = [
    Security("XX0DEMOWRLD1", "Demo World ETF", 60.0, 108.0),
    Security("XX0DEMOTECH2", "Demo Tech Inc.", 20.0, 56.0),
    Security("XX0DEMOBANK3", "Demo Bank AG", 55.0, 72.0),
    Security("XX0DEMOENRG4", "Demo Energy plc", 40.0, 21.0),
    Security("XX0DEMOHLTH5", "Demo Health Corp", 90.0, 131.0),
    Security("XX0DEMOSMLL6", "Demo Small Cap ETF", 35.0, 49.0),
]
WORLD, TECH, BANK, ENERGY, HEALTH, SMALL = (security.isin for security in SECURITIES)

# Two more ETFs for the strategies. Each has its own random generator, so adding them leaves the
# trades and prices of the others as they were.
STRATEGY_ETFS = [
    Security("XX0DEMOEMRG7", "Demo Emerging ETF", 25.0, 33.0),
    Security("XX0DEMOBOND8", "Demo Bond ETF", 48.0, 51.0),
]
EMERGING, BOND = (security.isin for security in STRATEGY_ETFS)
BY_ISIN = {security.isin: security for security in [*SECURITIES, *STRATEGY_ETFS]}

# isin -> (every how many months, first month, amount): the savings plans.
SAVINGS_PLANS = {
    WORLD: (3, (2021, 2), Decimal("400")),
    SMALL: (6, (2021, 1), Decimal("300")),
}
STRATEGY_PLANS = {
    EMERGING: (3, (2022, 2), Decimal("150")),
    BOND: (3, (2023, 3), Decimal("200")),
}

# (isin, date, whole shares). Whole-share buys; the savings plans are generated below.
WHOLE_BUYS = [
    (TECH, dt.date(2021, 3, 10), 3),
    (TECH, dt.date(2021, 9, 14), 2),
    (TECH, dt.date(2022, 2, 8), 3),
    (TECH, dt.date(2022, 11, 15), 2),
    (TECH, dt.date(2023, 3, 7), 3),
    (TECH, dt.date(2023, 9, 12), 10),
    (TECH, dt.date(2024, 4, 9), 6),
    (TECH, dt.date(2025, 2, 11), 8),
    (BANK, dt.date(2021, 6, 15), 20),
    (BANK, dt.date(2022, 4, 5), 25),
    (BANK, dt.date(2023, 1, 17), 30),
    (BANK, dt.date(2024, 5, 14), 20),
    (BANK, dt.date(2025, 3, 18), 15),
    (BANK, dt.date(2026, 2, 10), 10),
    (ENERGY, dt.date(2021, 4, 13), 50),
    (ENERGY, dt.date(2021, 10, 12), 40),
    (ENERGY, dt.date(2022, 3, 15), 60),
    (ENERGY, dt.date(2022, 9, 13), 50),
    (ENERGY, dt.date(2023, 5, 16), 80),
    (ENERGY, dt.date(2024, 2, 13), 60),
    (HEALTH, dt.date(2021, 5, 11), 15),
    (HEALTH, dt.date(2021, 12, 7), 20),
    (HEALTH, dt.date(2022, 8, 9), 25),
    (HEALTH, dt.date(2023, 10, 10), 20),
    (HEALTH, dt.date(2024, 9, 10), 25),
]

SELLS = [
    (BANK, dt.date(2022, 10, 11), 30),
    (ENERGY, dt.date(2025, 1, 14), 100),
    (TECH, dt.date(2024, 11, 12), 15),
    (BANK, dt.date(2025, 6, 10), 50),
    (HEALTH, dt.date(2026, 3, 10), 40),
    (TECH, dt.date(2026, 4, 14), 8),
]

ADJUSTMENT_ROWS = [
    {
        "kind": "opening_lot",
        "date": "2020-12-31",
        "isin": BANK,
        "qty": "40",
        "cost": "2800.00",
        "note": "Held before the first statement (demo)",
    },
    {
        "kind": "split",
        "date": SPLIT_DATE.isoformat(),
        "isin": TECH,
        "ratio": str(SPLIT_RATIO),
        "note": "4-for-1 split (demo)",
    },
]

# The securities map. Bank has no ticker and Small Cap has no classification, so the UI shows
# "no ticker" and "Unclassified" too. Tech trades in USD and Energy in GBP, so the currency
# view has more than one slice.
DEMO_MAP = [
    MapRow(
        isin=WORLD,
        ticker="DEMW.DE",
        sector="Diversified",
        region="World",
        asset_class="ETF",
        currency="EUR",
    ),
    MapRow(
        isin=TECH,
        ticker="DEMT",
        sector="Technology",
        region="USA",
        asset_class="Stock",
        currency="USD",
    ),
    MapRow(
        isin=BANK,
        sector="Financials",
        region="Germany",
        asset_class="Stock",
        currency="EUR",
        note="no ticker on purpose (demo)",
    ),
    MapRow(
        isin=ENERGY,
        ticker="DEME.L",
        sector="Energy",
        region="UK",
        asset_class="Stock",
        currency="GBP",
    ),
    MapRow(
        isin=HEALTH,
        ticker="DEMH.DE",
        sector="Health",
        region="USA",
        asset_class="Stock",
        currency="EUR",
    ),
    MapRow(isin=SMALL, ticker="DEMS.DE", currency="EUR", note="unclassified on purpose (demo)"),
    MapRow(
        isin=EMERGING,
        ticker="DEMM.DE",
        sector="Diversified",
        region="Emerging markets",
        asset_class="ETF",
        currency="EUR",
    ),
    MapRow(
        isin=BOND,
        ticker="DEMB.DE",
        sector="Bonds",
        region="Europe",
        asset_class="ETF",
        currency="EUR",
    ),
]


@dataclass(frozen=True)
class Trade:
    type: EventType
    isin: str
    date: dt.date
    time: dt.time
    qty: Decimal
    price: Decimal
    fee: Decimal


def month_index(day: dt.date) -> int:
    return (day.year - FIRST_MONTH[0]) * 12 + day.month - FIRST_MONTH[1]


def weekday(day: dt.date) -> dt.date:
    while day.weekday() >= 5:
        day += dt.timedelta(days=1)
    return day


def monthly_noise(rng: random.Random) -> list[float]:
    return [rng.uniform(-0.05, 0.05) for _ in range(LAST_MONTH_INDEX + 2)]


def make_noise(rng: random.Random) -> dict[str, list[float]]:
    noise = {security.isin: monthly_noise(rng) for security in SECURITIES}
    for number, security in enumerate(STRATEGY_ETFS, start=1):
        noise[security.isin] = monthly_noise(random.Random(SEED + 100 + number))
    return noise


def price_at(noise: dict[str, list[float]], isin: str, day: dt.date) -> Decimal:
    """The price printed on a trade or statement that day. A trend with noise per month; before
    the split the Tech price is four times the split-adjusted price."""
    security = BY_ISIN[isin]
    index = max(0, month_index(day))
    fraction = min(index / LAST_MONTH_INDEX, 1.0)
    adjusted = security.start * (security.end / security.start) ** fraction
    adjusted *= 1 + noise[isin][index]
    if isin == TECH and day < SPLIT_DATE:
        adjusted *= SPLIT_RATIO
    return Decimal(f"{adjusted:.2f}")


def savings_plan_dates(step: int, first: tuple[int, int]) -> list[dt.date]:
    """The 8th (or the next weekday) of every `step` months from the month `first`."""
    last_index = LAST_MONTH_INDEX - 1  # the last buy is a month before the last statement
    dates = []
    index = (first[0] - FIRST_MONTH[0]) * 12 + first[1] - FIRST_MONTH[1]
    while index <= last_index:
        year, month = divmod(index + FIRST_MONTH[1] - 1, 12)
        dates.append(weekday(dt.date(FIRST_MONTH[0] + year, month + 1, 8)))
        index += step
    return dates


def make_trade(
    noise: dict[str, list[float]],
    rng: random.Random,
    kind: EventType,
    isin: str,
    day: dt.date,
    qty: Decimal,
    fee: Decimal,
) -> Trade:
    time = dt.time(rng.randint(9, 16), rng.randint(0, 59), rng.randint(0, 59))
    return Trade(kind, isin, day, time, qty, price_at(noise, isin, day), fee)


def make_savings(
    noise: dict[str, list[float]],
    rng: random.Random,
    plans: dict[str, tuple[int, tuple[int, int], Decimal]],
) -> list[Trade]:
    trades = []
    for isin, (step, first, amount) in plans.items():
        for day in savings_plan_dates(step, first):
            # A savings plan buys a fractional quantity for a fixed amount, with no fee.
            price = price_at(noise, isin, day)
            qty = (amount / price).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
            trades.append(make_trade(noise, rng, EventType.BUY, isin, day, qty, Decimal("0")))
    return trades


def make_trades(noise: dict[str, list[float]], rng: random.Random) -> list[Trade]:
    def trade(kind: EventType, isin: str, day: dt.date, qty: Decimal, fee: Decimal) -> Trade:
        return make_trade(noise, rng, kind, isin, day, qty, fee)

    trades = make_savings(noise, rng, SAVINGS_PLANS)
    for isin, day, shares in WHOLE_BUYS:
        trades.append(trade(EventType.BUY, isin, weekday(day), Decimal(shares), ORDER_FEE))
    for isin, day, shares in SELLS:
        trades.append(trade(EventType.SELL, isin, weekday(day), Decimal(shares), ORDER_FEE))
    return sorted(trades, key=lambda item: (item.date, item.time, item.isin))


def make_events(trades: list[Trade], first_number: int = 1) -> list[Event]:
    events = []
    for number, item in enumerate(trades, start=first_number):
        gross = (item.qty * item.price).quantize(CENT, rounding=ROUND_HALF_UP)
        net = gross + item.fee if item.type == EventType.BUY else gross - item.fee
        events.append(
            Event(
                event_id=f"demo:{900000000 + number}.001",
                type=item.type,
                date=item.date,
                time=item.time,
                isin=item.isin,
                name=BY_ISIN[item.isin].name,
                qty=item.qty,
                price=item.price,
                gross_amount=gross,
                fee=item.fee,
                net_amount=net,
                currency="EUR",
                venue="Demo Exchange",
                source_module="demo",
                source_file="demo.csv",
            )
        )
    return events


def adjustments_from_rows() -> list[Adjustment]:
    return [Adjustment(**row) for row in ADJUSTMENT_ROWS]


def with_ing_gains(events: list[Event], adjustments: list[Adjustment]) -> list[Event]:
    """Set realized_gain_ing on each sell from our own ledger, so the demo reconciles exactly."""
    ledger = build_ledger(events, adjustments)
    assert not ledger.uncovered, "a demo sell has no lots to consume"
    gains = {
        disposal.event_id: disposal.gain.quantize(CENT, rounding=ROUND_HALF_UP)
        for disposal in ledger.disposals
    }
    return [
        event.model_copy(update={"realized_gain_ing": gains[event.event_id]})
        if event.type == EventType.SELL
        else event
        for event in events
    ]


def quarter_ends() -> list[dt.date]:
    return [
        dt.date(year, month, day)
        for year in range(2021, 2027)
        for month, day in ((3, 31), (6, 30), (9, 30), (12, 31))
        if (year, month) <= (2026, 9)
    ]


def make_statements(
    events: list[Event], adjustments: list[Adjustment], noise: dict[str, list[float]]
) -> list[Statement]:
    statements = []
    for day in quarter_ends():
        ledger = build_ledger(events, adjustments, as_of=day)
        positions = []
        for isin in sorted(ledger.positions):
            qty = ledger.positions[isin].qty
            price = price_at(noise, isin, day)
            positions.append(
                StatementPosition(
                    isin=isin,
                    name=BY_ISIN[isin].name,
                    qty=qty,
                    currency="EUR",
                    price=price,
                    market_value=(qty * price).quantize(CENT, rounding=ROUND_HALF_UP),
                )
            )
        statements.append(
            Statement(
                statement_id=f"demo:depot:{day.isoformat()}",
                date=day,
                positions=tuple(positions),
                source_module="demo",
                source_file=f"depot_{day.isoformat()}.json",
            )
        )
    return statements


# What the cache holds per ticker: the currency of the listing and the dividends (ex-date month
# and day, amount). Tech is USD and Energy GBP, so both fall back to their statement value and
# their dividends count as "not converted". World pays none, like an accumulating ETF.
PRICE_DAYS = (dt.date(2026, 10, 1), dt.date(2026, 10, 30))
DEMO_MARKET = {
    "DEMW.DE": (WORLD, "EUR", []),
    "DEMT": (TECH, "USD", [((3, 12), "0.20"), ((9, 12), "0.20")]),
    "DEME.L": (ENERGY, "GBP", [((6, 20), "0.30")]),
    "DEMH.DE": (HEALTH, "EUR", [((3, 15), "0.60"), ((6, 15), "0.60"), ((9, 15), "0.60")]),
    "DEMS.DE": (SMALL, "EUR", []),
    "DEMM.DE": (EMERGING, "EUR", [((4, 10), "0.25"), ((10, 10), "0.25")]),
    "DEMB.DE": (BOND, "EUR", [((5, 20), "0.55")]),
}


def make_market(noise: dict[str, list[float]]) -> dict[str, TickerData]:
    first, last = PRICE_DAYS
    days = [
        first + dt.timedelta(days=offset)
        for offset in range((last - first).days + 1)
        if (first + dt.timedelta(days=offset)).weekday() < 5
    ]
    result = {}
    for ticker, (isin, currency, dividend_days) in DEMO_MARKET.items():
        prices = [PricePoint(day, price_at(noise, isin, day), currency) for day in days]
        dividends = [
            DividendPoint(dt.date(year, month, day), Decimal(amount), currency)
            for year in range(2021, 2027)
            for (month, day), amount in dividend_days
            if dt.date(year, month, day) <= dt.date(2026, 9, 30)
        ]
        result[ticker] = TickerData(prices=prices, dividends=dividends)
    return result


# The benchmarks: ticker -> (label, price on the first day, price on the last day, dividend as
# (month, day, amount) paid every year). Both are quoted in EUR. The ETF distributes; the stock
# pays nothing, so its dividend file is empty. Each has its own random generator, so the files
# above do not change when a benchmark does.
BENCHMARK_LAST_DAY = dt.date(2026, 10, 30)
DEMO_BENCHMARKS = {
    "DEMIDX.DE": ("Demo World ETF", 100.0, 190.0, [(6, 15, "1.20")]),
    "DEMBIG.DE": ("Demo Big Stock", 80.0, 150.0, []),
}


def make_benchmarks(first_day: dt.date) -> dict[str, TickerData]:
    """A weekday close for each benchmark from `first_day` to the last day: a trend with a
    smoothed random wobble, plus the yearly dividends."""
    days = [
        first_day + dt.timedelta(days=offset)
        for offset in range((BENCHMARK_LAST_DAY - first_day).days + 1)
        if (first_day + dt.timedelta(days=offset)).weekday() < 5
    ]
    result = {}
    for number, (ticker, (_, start, end, payments)) in enumerate(DEMO_BENCHMARKS.items(), start=1):
        rng = random.Random(SEED + number)
        wobble = 0.0
        prices = []
        for index, day in enumerate(days):
            wobble = 0.9 * wobble + rng.uniform(-0.006, 0.006)
            trend = start * (end / start) ** (index / (len(days) - 1))
            prices.append(PricePoint(day, Decimal(f"{trend * (1 + wobble):.2f}"), "EUR"))
        dividends = [
            DividendPoint(weekday(dt.date(year, month, day)), Decimal(amount), "EUR")
            for year in range(first_day.year, BENCHMARK_LAST_DAY.year + 1)
            for month, day, amount in payments
            if dt.date(year, month, day) > first_day
        ]
        result[ticker] = TickerData(prices=prices, dividends=dividends)
    return result


def write_benchmarks(path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(BENCHMARK_COLUMNS)
        for ticker, (label, *_) in DEMO_BENCHMARKS.items():
            writer.writerow([ticker, label])


# One solid colour per picture, under fixed names so the output is repeatable.
DEMO_PICTURES = {
    f"{1:032x}.png": (192, 86, 70),
    f"{2:032x}.png": (214, 160, 62),
    f"{3:032x}.png": (72, 140, 104),
}

# The demo depot is worth about 39,000 at the end. The target is about 4 times that, a round
# number, so the first of the three pictures shows. The target date is ten years after the last
# benchmark day. The numbers are not computed.
DEMO_GOAL = Goal(
    target=Decimal("150000"),
    target_date=dt.date(2036, 10, 30),
    monthly=Decimal("300"),
    years=20,
    inflation_pct=Decimal("2"),
    images=list(DEMO_PICTURES),
)


# "Core" drifts out of its band (the World ETF grew past 70 %), so the demo shows a rebalancing
# plan; "Safety" has one member and is always on target.
DEMO_STRATEGIES = {
    "version": 1,
    "strategies": [
        {
            "id": "core",
            "name": "Core",
            "band_pp": "5",
            "members": [
                {"isin": WORLD, "target_pct": "70"},
                {"isin": EMERGING, "target_pct": "30"},
            ],
        },
        {
            "id": "safety",
            "name": "Safety",
            "band_pp": "5",
            "members": [{"isin": BOND, "target_pct": "100"}],
        },
    ],
}


def _shares(**names: str) -> list[dict[str, str]]:
    return [{"name": name.replace("_", " "), "pct": pct} for name, pct in names.items()]


# Invented factsheet figures. The Small Cap ETF has none, and the bonds have no sectors, so the
# demo also shows missing data.
DEMO_EXPOSURE = {
    "version": 1,
    "funds": [
        {
            "isin": WORLD,
            "as_of": "2026-09-30",
            "countries": _shares(
                United_States="62",
                Japan="8",
                United_Kingdom="6",
                France="4",
                Switzerland="4",
                Germany="3",
            ),
            "sectors": _shares(
                Information_Technology="25",
                Financials="16",
                Health_Care="12",
                Consumer_Discretionary="11",
                Industrials="11",
                Communication_Services="8",
                Consumer_Staples="7",
                Energy="4",
                Materials="3",
                Utilities="2",
            ),
        },
        {
            "isin": EMERGING,
            "as_of": "2026-06-30",
            "countries": _shares(China="30", India="20", Taiwan="17", South_Korea="11", Brazil="5"),
            "sectors": _shares(
                Information_Technology="24",
                Financials="22",
                Consumer_Discretionary="13",
                Communication_Services="9",
            ),
        },
        {
            "isin": BOND,
            "as_of": "2026-09-30",
            "countries": _shares(Germany="40", France="30", Italy="15"),
            "sectors": [],
        },
    ],
}


def png(colour: tuple[int, int, int], size: int = 32) -> bytes:
    """A square PNG of one colour."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        checksum = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    # 8 bits per channel, RGB; each row starts with the filter byte 0.
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    rows = (b"\x00" + bytes(colour) * size) * size
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def write_pictures(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    # Every other picture goes, however new: the demo set is rebuilt from nothing.
    prune(folder, DEMO_PICTURES, [], float("inf"))
    for name, colour in DEMO_PICTURES.items():
        (folder / name).write_bytes(png(colour))


def write_adjustments(path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in ADJUSTMENT_ROWS:
            writer.writerow({key: row.get(key, "") for key in COLUMNS})


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python tools/make_demo_data.py OUT_DIR", file=sys.stderr)
        return 2
    out = Path(args[0])

    rng = random.Random(SEED)
    noise = make_noise(rng)
    adjustments = adjustments_from_rows()
    events = make_events(make_trades(noise, rng))
    extra = make_savings(noise, random.Random(SEED + 100), STRATEGY_PLANS)
    extra = sorted(extra, key=lambda item: (item.date, item.time, item.isin))
    events += make_events(extra, first_number=len(events) + 1)
    events = with_ing_gains(events, adjustments)
    statements = make_statements(events, adjustments, noise)

    statements_dir = out / "raw" / "ing" / "auszug"
    statements_dir.mkdir(parents=True, exist_ok=True)
    for stale in statements_dir.glob("*.json"):
        stale.unlink()
    write_events(out / "events.csv", events)
    write_adjustments(out / "adjustments.csv")
    write_securities(out / "securities.csv", DEMO_MAP)
    for ticker, data in make_market(noise).items():
        write_ticker(out / "market", ticker, data)
    write_benchmarks(out / "benchmarks.csv")
    write_pictures(out / "goal-images")
    write_goal(out / "goal.json", DEMO_GOAL)
    write_strategies(out / "strategies.json", parse_strategies(DEMO_STRATEGIES))
    write_exposure(out / "exposure.json", parse_exposure(DEMO_EXPOSURE))
    first_flow = min([event.date for event in events] + [item.date for item in adjustments])
    for ticker, data in make_benchmarks(first_flow).items():
        write_ticker(out / "market", ticker, data)
    for statement in statements:
        path = statements_dir / statement.source_file
        path.write_text(statement.model_dump_json(indent=2) + "\n", encoding="utf-8")

    report = run(out / "events.csv", out / "adjustments.csv", statements_dir)
    print(
        f"wrote {report.buys} buys, {report.sells} sells, {report.adjustments} adjustments, "
        f"{report.statements} statements; verdict: {report.verdict}"
    )
    return 0 if report.verdict == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
