# modules

## Purpose
`modules/` holds one subpackage per source: a bank, a broker, later gold or an API. Each module
turns one kind of input (a PDF, a CSV, a web response) into `core.Event` rows. The module
contract is the same for every source, so the rest of the app never branches on the source.

A module is not responsible for charts, the UI, storing files, or the ledger. It does not
call other modules.

## Interface
- Contract: `parse(pdf: Path | bytes, source_file: str) -> list[Event]`. Called by
  `importer.import_folder` (`just import` and the Import button).
  It returns `[]` for a document that holds no trades (a depot statement). ING parses and
  checks it first, so a broken statement still fails the import.
- Optional: `parse_statement(pdf: Path | bytes, source_file: str) -> Statement`, for a bank that
  prints depot statements. Called by `src/gibbon_finance/reconcile.py`.
- Testable form: `parse_text(text: str, source_file: str) -> list[Event]`. Called by `parse`
  and by the tests, which use fixture text instead of PDFs.
- `source_file` is a bare file name, never a path. The importer passes `pdf.name`.
- Each module exposes its own `parse` and `parse_text` (for ING: `gibbon_finance.modules.ing`).

## How it works
1. The module extracts text from its input. ING uses `pdf.extract_text`, which may raise `ParseError`.
2. It detects the document type from the text. Unknown or unsupported types raise
   `UnsupportedDocumentError`.
3. It parses the text into `Event` rows. Labels anchor the values, not line positions.
4. It calls `core.checks.verify(event)` on every event. A failing check raises `ChecksumError`.
5. It returns the list of events.

## Decisions and reasons
- **One contract for every source.** The ledger and the UI accept one `Event` shape. Adding a
  source means adding a module, not changing the core.
- **Modules import only `core`.** This keeps each module testable without the API, and the
  API free of parsing rules. Rejected: a module calling another module's parser. Two banks
  can share a helper only through `core`. Document types within one module (e.g. ING's Kauf and
  Verkauf) may share a helper file directly, as `modules/ing/costs.py` does for cost-block labels.
- **Parsers must call `verify()` and fail loudly.** A wrong number is worse than no number. The
  parser raises instead of guessing.
- **No LLM extraction.** The PDFs are deterministic, and money values need exact checksums. An
  LLM can be wrong without a visible error, and it would send personal data to a model API.
- **`parse_text` exists for testing.** Tests run on anonymised text fixtures, so no PDF
  (and no personal data) is needed to run them.

## Invariants and gotchas
- Never touch the UI, charts or the network in a module. `just privacy-check` checks the
  network part.
- Never store PDF content or print it in an error message. Errors name the field or the line
  type. A line in a message is allowed only when it is the cause of the error (for example an
  unknown cost line).
- `Event.event_id` is built by the module, as `f"{source_module}:{order_number}"`.
- Money stays `Decimal`. Use `core.numbers` for German formats. Never use `float`.

## How to extend
To add a new source:
1. Create `src/gibbon_finance/modules/<name>/` with `__init__.py` (`parse`, `parse_text`), and any
   helper files (for example `pdf.py`, one document type per file).
2. Write `src/gibbon_finance/modules/<name>/ARCHITECTURE.md` with the seven headings.
3. Add fixtures: `just fixture PDF NAME` for each document type (see `tests/ARCHITECTURE.md`).
4. Write parser tests on the fixture text, and a checksum-failure test.
5. Register the module in `importer.MODULES`. Its PDFs go into `data/raw/<name>/`: the folder
   name picks the module.
6. Add the module to `OVERVIEW.md` (module map and the iteration status).

## Known gaps
- The registry is a plain dict, `importer.MODULES`, and covers trades only. Depot statements are
  read from `ing` directly.
- No shared helper module for PDF extraction. The ING `pdf.py` is the only one.
- The contract has no streaming or partial results. A module returns all events or raises.
