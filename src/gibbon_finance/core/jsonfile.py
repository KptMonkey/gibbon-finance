"""The small JSON files the API reads and writes in the data folder. Error texts name keys and
positions, never the values in the file."""

import json
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from gibbon_finance.core.files import write_atomically


def read_json(path: Path, error: type[Exception]) -> object:
    """The parsed content, with numbers as `Decimal`. Raises `error` for a file that is not
    UTF-8 JSON."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), parse_float=Decimal)
    except UnicodeDecodeError:
        # The message of this error would quote bytes of the file.
        raise error("Invalid JSON: not UTF-8 text") from None
    except json.JSONDecodeError as exc:
        raise error(f"Invalid JSON: {exc}") from None


def write_json(path: Path, content: object) -> None:
    """Replace the file atomically. A failure leaves the old file."""
    write_atomically(Path(path), json.dumps(content, indent=2, ensure_ascii=False) + "\n")


def describe(exc: ValidationError) -> str:
    """One `key[position].key: message` part per error."""
    parts = []
    for item in exc.errors():
        where = ""
        for step in item["loc"]:
            where += f"[{step}]" if isinstance(step, int) else f".{step}" if where else step
        message = item["msg"].removeprefix("Value error, ")
        parts.append(f"{where}: {message}" if where else message)
    return "; ".join(parts)
