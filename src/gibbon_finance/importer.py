import sys
from dataclasses import dataclass
from pathlib import Path

from gibbon_finance.core.errors import ChecksumError, ParseError
from gibbon_finance.inputs import STATEMENTS_FOLDER, load_statements
from gibbon_finance.modules import ing
from gibbon_finance.store import StoreConflictError, StoreError, upsert

MODULES = {"ing": ing}


@dataclass
class ImportReport:
    files: int
    parsed: int
    failed: int
    added: int
    unchanged: int
    failures: list[tuple[str, str, str]]


def import_folder(root: Path, store_path: Path) -> ImportReport:
    """Import every *.pdf under root into the store. Nothing is written if any file fails."""
    root = Path(root)
    pdfs = sorted(root.rglob("*.pdf"))
    events = []
    failures: list[tuple[str, str, str]] = []

    for pdf in pdfs:
        try:
            module_name = pdf.relative_to(root).parts[0]
            module = MODULES.get(module_name)
            if module is None:
                raise ParseError(f"Unknown module folder: {module_name!r}")
            events.extend(module.parse(pdf, pdf.name))
        except (ParseError, ChecksumError) as exc:
            failures.append((pdf.name, type(exc).__name__, str(exc)))

    parsed = len(pdfs) - len(failures)
    if not failures:
        # The check the dashboard makes on the statements it reads, so a pair it would reject
        # (the same date, other positions) fails here and not on the next dashboard load.
        try:
            load_statements(root / STATEMENTS_FOLDER)
        except (ParseError, ChecksumError) as exc:
            failures.append((str(STATEMENTS_FOLDER), type(exc).__name__, str(exc)))

    added = unchanged = 0
    if not failures:
        result = upsert(store_path, events)
        added, unchanged = result.added, result.unchanged

    return ImportReport(
        files=len(pdfs),
        parsed=parsed,
        failed=len(failures),
        added=added,
        unchanged=unchanged,
        failures=failures,
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    verbose = "--verbose" in args
    positional = [arg for arg in args if arg != "--verbose"]
    if len(positional) != 2:
        print("usage: python -m gibbon_finance.importer ROOT STORE [--verbose]", file=sys.stderr)
        return 2

    try:
        report = import_folder(Path(positional[0]), Path(positional[1]))
    except (StoreError, StoreConflictError) as exc:
        # The store itself is unusable (e.g. an old header). The message says what to do.
        print(str(exc), file=sys.stderr)
        return 2
    print(
        f"{report.files} files, {report.parsed} parsed, {report.failed} failed, "
        f"{report.added} added, {report.unchanged} unchanged"
    )
    for name, error_class, message in report.failures:
        line = f"  {name}  {error_class}"
        if verbose:
            line += f"  {message}"
        print(line)
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
