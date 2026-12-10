import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from gibbon_finance.core.checks import verify
from gibbon_finance.core.errors import ChecksumError, invalid_fields
from gibbon_finance.core.event import Event
from gibbon_finance.core.files import write_atomically

FIELDS = list(Event.model_fields.keys())

# source_file is provenance, not economic data. Two real PDFs can describe the same trade under
# different file names (a re-exported or re-saved document); that is a duplicate, not a conflict.
IDENTITY_FIELDS = [field for field in FIELDS if field != "source_file"]


class StoreError(Exception):
    """A stored row is invalid. Names the line number and the field, never the value."""


class StoreConflictError(Exception):
    """One or more event_ids already exist with different field values."""

    def __init__(self, conflicts: dict[str, list[str]]) -> None:
        self.conflicts = conflicts
        parts = (f"{event_id}: {', '.join(fields)}" for event_id, fields in conflicts.items())
        super().__init__(f"conflicting event(s): {'; '.join(parts)}")


@dataclass(frozen=True)
class UpsertResult:
    added: int
    unchanged: int
    total: int


def read_events(path: Path) -> list[Event]:
    """Read the store. A missing file is an empty store, not an error.

    Every row is checked again, as if it were new: the store feeds every metric, and a row
    edited by hand or written by an older version must not pass unnoticed.
    """
    path = Path(path)
    if not path.exists():
        return []
    events = []
    seen_ids: set[str] = set()
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        # The message of this error would quote bytes of the file.
        raise StoreError(f"{path.name}: not UTF-8 text") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames != FIELDS:
        raise StoreError("Unexpected header. Delete the file and run just import.")
    for line_number, row in enumerate(reader, start=2):
        if None in row:
            raise StoreError(f"Line {line_number}: too many cells")
        data = {key: (None if value == "" else value) for key, value in row.items()}
        try:
            event = Event(**data)
        except ValidationError as exc:
            raise StoreError(
                f"Line {line_number}: invalid value for {invalid_fields(exc)}"
            ) from None
        if event.event_id in seen_ids:
            raise StoreError(f"Line {line_number}: duplicate event_id")
        seen_ids.add(event.event_id)
        try:
            verify(event)
        except ChecksumError as exc:
            names = ", ".join(check.name for check in exc.checks if not check.ok)
            raise StoreError(f"Line {line_number}: failed check {names}") from None
        events.append(event)
    return events


def write_events(path: Path, events: list[Event]) -> None:
    """Write the whole store, sorted by (date, event_id), atomically."""
    ordered = sorted(events, key=lambda event: (event.date, event.event_id))
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(FIELDS)
    for event in ordered:
        writer.writerow([_cell(getattr(event, field)) for field in FIELDS])
    write_atomically(Path(path), buffer.getvalue())


def upsert(path: Path, events: list[Event]) -> UpsertResult:
    """Add new events by event_id. A changed existing event raises; nothing is written then.

    source_file is excluded from the comparison: a duplicate PDF saved under a different name
    is counted unchanged, keeping whichever source_file was stored first.
    """
    existing = read_events(path)
    by_id = {event.event_id: event for event in existing}

    new_events: list[Event] = []
    unchanged = 0
    conflicts: dict[str, list[str]] = {}
    for event in events:
        old = by_id.get(event.event_id)
        if old is None:
            new_events.append(event)
            by_id[event.event_id] = event
        elif all(getattr(old, field) == getattr(event, field) for field in IDENTITY_FIELDS):
            unchanged += 1
        else:
            conflicts[event.event_id] = [
                field for field in IDENTITY_FIELDS if getattr(old, field) != getattr(event, field)
            ]

    if conflicts:
        raise StoreConflictError(conflicts)

    if new_events:
        write_events(path, existing + new_events)

    added = len(new_events)
    return UpsertResult(added=added, unchanged=unchanged, total=added + unchanged)


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return str(value)
