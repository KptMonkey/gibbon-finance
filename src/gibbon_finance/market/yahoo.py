"""The only file that talks to Yahoo. Everything else sees plain dataclasses.

The library is imported inside the function, so a normal install (no `market` extra) has no
network code and the API can never reach it by accident.
"""

import math
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from types import ModuleType

from gibbon_finance.market.cache import DividendPoint, FetchError, PricePoint, TickerData

# Yahoo sends floats with binary noise (float32 behind a float64). Round to more places than any
# quote or dividend has, so the cache holds the number Yahoo means and not its noise.
PRICE_PLACES = Decimal("0.0001")
DIVIDEND_PLACES = Decimal("0.000001")


def ensure_installed() -> None:
    _load()


def fetch_ticker(ticker: str, start: date, end: date) -> TickerData:
    """Daily closes and dividends for `ticker` from `start` up to but not including `end`.

    `Close` is split-adjusted but not dividend-adjusted, and the dividends are split-adjusted
    too (checked in the iteration 4 spike). The currency is the one Yahoo reports for the listing.
    An empty answer raises: Yahoo returns no rows, not an error, for a wrong ticker.
    """
    yf = _load()
    handle = yf.Ticker(ticker)
    frame = handle.history(
        start=start.isoformat(), end=end.isoformat(), auto_adjust=False, actions=True
    )
    if frame.empty:
        raise FetchError("no rows returned")
    currency = handle.history_metadata.get("currency")
    if not isinstance(currency, str) or len(currency) != 3:
        raise FetchError("no currency reported")

    # A value that rounds to zero is dropped: the cache reader rejects it, and one such row would
    # otherwise make every dashboard request fail until the next fetch.
    prices = [
        PricePoint(timestamp.date(), value, currency)
        for timestamp, close in frame["Close"].items()
        if not math.isnan(close) and (value := _decimal(close, PRICE_PLACES)) > 0
    ]
    dividends = [
        DividendPoint(timestamp.date(), value, currency)
        for timestamp, amount in frame["Dividends"].items()
        if not math.isnan(amount) and (value := _decimal(amount, DIVIDEND_PLACES)) > 0
    ]
    return TickerData(prices=prices, dividends=dividends)


def _decimal(value: float, places: Decimal) -> Decimal:
    return Decimal(repr(float(value))).quantize(places, rounding=ROUND_HALF_UP)


def _load() -> ModuleType:
    try:
        import yfinance
    except ImportError:
        raise FetchError("the market extra is not installed; run just fetch-market") from None
    return yfinance
