"""The securities map: which ticker, sector, region, class and currency an ISIN has.

The user keeps it by hand in data/securities.csv. It is the only input the fetch command
sends anywhere (the ticker, never the ISIN, name or quantity).
"""

import csv
import io
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from gibbon_finance.core.errors import ChecksumError, invalid_fields
from gibbon_finance.core.files import write_atomically
from gibbon_finance.ledger.adjustments import AdjustmentsError, read_adjustments
from gibbon_finance.ledger.fifo import LedgerError, build_ledger
from gibbon_finance.store import StoreError, read_events

COLUMNS = ["isin", "ticker", "sector", "region", "asset_class", "currency", "note"]
# The ticker goes into a network request, so it may hold only characters a ticker holds.
TICKER_PATTERN = r"^[A-Za-z0-9^][A-Za-z0-9.=^-]{0,19}$"


class Security(BaseModel):
    """One row of the map. An empty cell is None, which shows as "Unclassified" or "no ticker"."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    isin: str = Field(pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    ticker: str | None = Field(default=None, pattern=TICKER_PATTERN)
    sector: str | None = None
    region: str | None = None
    asset_class: str | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    note: str | None = None


class SecuritiesError(Exception):
    """A securities row is invalid. Names the line number and the field, never the value."""


def read_securities(path: Path) -> dict[str, Security]:
    """Read the map by ISIN. A missing file means no map, not an error."""
    path = Path(path)
    if not path.exists():
        return {}
    securities: dict[str, Security] = {}
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        # The message of this error would quote bytes of the file.
        raise SecuritiesError(f"{path.name}: not UTF-8 text") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames != COLUMNS:
        raise SecuritiesError("Unexpected header")
    for line_number, row in enumerate(reader, start=2):
        if None in row:
            raise SecuritiesError(f"Line {line_number}: too many cells")
        if None in row.values():
            raise SecuritiesError(f"Line {line_number}: too few cells")
        data = {key: (value.strip() or None) for key, value in row.items()}
        try:
            security = Security(**data)
        except ValidationError as exc:
            raise SecuritiesError(
                f"Line {line_number}: invalid value for {invalid_fields(exc)}"
            ) from None
        if security.isin in securities:
            raise SecuritiesError(f"Line {line_number}: duplicate isin")
        securities[security.isin] = security
    return securities


def write_securities(path: Path, securities: list[Security]) -> None:
    """Write the map in the given order, atomically."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for security in securities:
        writer.writerow([getattr(security, column) or "" for column in COLUMNS])
    write_atomically(Path(path), buffer.getvalue())


def add_missing(existing: dict[str, Security], wanted: dict[str, str]) -> list[Security]:
    """The map plus a blank row for every wanted ISIN it lacks. `wanted` maps ISIN to name.

    Existing rows come first and are never changed. The name goes into `note`, so the user can
    tell which ISIN is which.
    """
    added = [
        Security(isin=isin, note=name or None)
        for isin, name in sorted(wanted.items(), key=lambda item: (item[1], item[0]))
        if isin not in existing
    ]
    return [*existing.values(), *added]


def add_open_positions(
    securities_path: Path, events_path: Path, adjustments_path: Path
) -> tuple[int, int, int]:
    """Add a blank row for every open ISIN the map lacks. Writes only when something is added.

    Returns (added, kept, without ticker). Raises SecuritiesError, StoreError, AdjustmentsError,
    LedgerError or ChecksumError, and writes nothing then.
    """
    existing = read_securities(securities_path)
    events = read_events(events_path)
    adjustments = read_adjustments(adjustments_path)
    ledger = build_ledger(events, adjustments)

    wanted = {isin: position.name for isin, position in ledger.positions.items()}
    merged = add_missing(existing, wanted)
    added = len(merged) - len(existing)
    if added:
        write_securities(securities_path, merged)
    without_ticker = sum(1 for security in merged if security.ticker is None)
    return added, len(existing), without_ticker


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        usage = "usage: python -m gibbon_finance.market.securities SECURITIES EVENTS ADJUSTMENTS"
        print(usage, file=sys.stderr)
        return 2

    try:
        added, kept, without_ticker = add_open_positions(*(Path(arg) for arg in args))
    except (SecuritiesError, StoreError, AdjustmentsError, LedgerError, ChecksumError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    print(f"securities: {added} added, {kept} kept; {without_ticker} without ticker")
    return 0


if __name__ == "__main__":
    sys.exit(main())
