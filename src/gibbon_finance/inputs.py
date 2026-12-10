"""Load the statements folder for reconcile and the dashboard. I/O, so it sits at top level."""

from pathlib import Path

from pydantic import ValidationError

from gibbon_finance.core.errors import ParseError, invalid_fields
from gibbon_finance.core.statement import Statement
from gibbon_finance.modules import ing

# Where the Depotauszug files live under the raw folder.
STATEMENTS_FOLDER = Path("ing") / "auszug"


class DuplicateStatementError(ParseError):
    """Two files carry the same statement_id with different positions. Names the id."""


# Parsing 26 PDFs takes seconds, so each file is parsed once per process. Memory only.
_cache: dict[tuple[Path, int, int], Statement] = {}


def load_statements(statements_dir: Path) -> list[Statement]:
    """Read every *.pdf (through the ING parser) and *.json (a serialised Statement) under the
    folder, sorted by date. A missing folder gives []. Real folders hold PDFs only; JSON exists
    for the committed demo data."""
    statements_dir = Path(statements_dir)
    if not statements_dir.exists():
        return []

    paths = sorted([*statements_dir.rglob("*.pdf"), *statements_dir.rglob("*.json")])
    by_id: dict[str, Statement] = {}
    for path in paths:
        statement = _load_one(path)
        existing = by_id.get(statement.statement_id)
        if existing is None:
            by_id[statement.statement_id] = statement
        elif existing.positions != statement.positions:
            raise DuplicateStatementError(f"Conflicting statements: {statement.statement_id}")

    return sorted(by_id.values(), key=lambda statement: (statement.date, statement.statement_id))


def _load_one(path: Path) -> Statement:
    stat = path.stat()
    key = (path, stat.st_mtime_ns, stat.st_size)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    if path.suffix == ".json":
        statement = _read_json(path)
    else:
        statement = ing.parse_statement(path, path.name)
    _cache[key] = statement
    return statement


def _read_json(path: Path) -> Statement:
    """Parse a JSON statement. A bad file raises ParseError naming the file and fields only."""
    try:
        return Statement.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise ParseError(f"{path.name}: invalid statement file ({invalid_fields(exc)})") from None
    except ValueError:
        raise ParseError(f"{path.name}: unreadable statement file") from None
