# store

## Purpose
`store` persists `Event` rows to a single CSV file, `data/events.csv`, and makes importing the
same PDF twice a no-op. It is the only place that writes the event store.

It does not parse PDFs, does not decide what counts as a duplicate trade, and does not compute
positions or gains. It is not a database: there is no query interface beyond "read everything".

## Interface
- `read_events(path: Path) -> list[Event]`: the whole store. A missing file returns `[]`.
  Raises `StoreError` on a header that is not `FIELDS`, a row with extra cells, a corrupt row,
  a repeated `event_id`, or a row that fails `verify`.
- `write_events(path: Path, events: list[Event]) -> None`: writes the whole store, sorted,
  atomically. Called by `upsert`, not directly by `importer`.
- `upsert(path: Path, events: list[Event]) -> UpsertResult`: adds events that are new by
  `event_id`, counts ones that already match, and raises `StoreConflictError` if any existing
  event would change. Called by `importer.import_folder`, which is the only caller. That runs
  from `just import` and, through `gibbon_finance.refresh`, from `POST /api/import`.
- `UpsertResult(added, unchanged, total)`, `StoreError`, `StoreConflictError`: see below.

## How it works
1. `read_events` opens the CSV with `csv.DictReader`, checks the header against `FIELDS`, turns
   `""` into `None`, and builds an `Event` per row. A row that fails `Event` validation raises
   `StoreError` naming the line number and the field — never the value. A row with extra cells,
   a repeated `event_id`, or a failed `verify` check raises `StoreError` naming the line and the
   check (`Line 3: failed check net_amount`), also never the value.
2. `upsert` reads the current store, indexes it by `event_id`, then classifies each incoming
   event: unseen id → added; seen id with identical fields → unchanged; seen id with any
   differing field → a conflict.
3. If there is any conflict, `upsert` raises `StoreConflictError` listing every conflicting
   `event_id` and its differing field names, and writes nothing.
4. Otherwise, if there is at least one new event, `write_events` sorts the existing and new
   events by `(date, event_id)` and writes them to a temp file in the same directory, then
   `os.replace`s it over the store. Nothing is written when there is nothing new.

## Decisions and reasons
- **CSV, not a database.** The store is CSV: diffable by hand, no dependency, works in any
  editor. `polars` arrives with the ledger; sqlite was rejected there for the same reason this
  module uses CSV — the store should be inspectable without a tool.
- **The header is `Event`'s field order**, read from `Event.model_fields` rather than duplicated
  as a literal list, so a new field on `Event` cannot silently drift out of sync with the CSV.
- **Decimal as printed text, not float.** `str(Decimal("150.00"))` round-trips as `"150.00"`.
  Using `float` or re-formatting would lose the printed precision the rest of the app relies on.
- **`event_id` is the idempotency key.** An `Event` is immutable once parsed from a PDF, so the
  same id must always mean the same row. Re-importing the same PDF produces a byte-identical
  event, which `upsert` counts as `unchanged`.
- **`source_file` is excluded from the equality and conflict comparison** (`IDENTITY_FIELDS` =
  every `Event` field but `source_file`). ING's export can
  carry the same order under two different file names, so a literal duplicate PDF must not block
  the whole import. `upsert` counts it `unchanged`; the stored `source_file` stays whichever was
  imported first. If anything *other* than `source_file` differs under the same `event_id`, it is
  still a conflict — only the file name is allowed to vary.
- **A changed row raises, it is never silently overwritten.** A different value under the same
  `event_id` means either a parser change (a regression) or a tampered file; both need a human
  to look, not an automatic overwrite that could hide either. Only the field names are in the
  error — the implementer must not print personal money values.
- **Atomic write.** A temp file plus `os.replace` means a crash mid-write cannot leave a
  truncated or half-sorted store; the old file stays valid until the new one is complete.
- **Sort order is `(date, event_id)`.** A stable order means a re-import with no new events
  produces a byte-identical file (`git diff` on the store, if it were tracked, would be empty),
  which is what the importer's idempotency test checks.

## Invariants and gotchas
- `data/events.csv` is personal data (dates, amounts, ISINs) and must stay gitignored. It is
  derived entirely from `data/raw/**`, so losing it only costs a re-import.
- `read_events`/`write_events` take any `Path`-like `path`; the importer is what fixes it to
  `data/events.csv`.
- A fractional residual sell (`…099` next to its main order `…098`) and a partial fill (`.002`)
  are each their own `event_id` and therefore their own row. `upsert` treats them as unrelated
  new events, not duplicates of the main order — this is intentional. A later iteration decides
  whether the ledger should merge them; the store must not "fix" this by deduplicating on
  anything but the exact `event_id`.
- `upsert` builds the new store in memory (`existing + new_events`) before writing; it does not
  stream, so it is not meant for a store with millions of rows. Fine for a personal portfolio.
- **A store that is not UTF-8 raises `StoreError("events.csv: not UTF-8 text")`,** not a
  `UnicodeDecodeError` that would carry bytes of the file. The store is written by us, so it is read
  as plain UTF-8 (no byte order mark).

## How to extend
- A new optional `Event` field: `write_events` and `read_events` pick it up automatically through
  `Event.model_fields`. There is no migration for *existing* rows — see Known gaps.
- A different conflict policy (e.g. an explicit `--force` to overwrite): add it as a parameter to
  `upsert`, not a second function; keep the default raise-on-conflict behaviour.

## Known gaps
- **No migration.** If `Event` gains a required field, every existing row in `events.csv`
  becomes invalid on the next `read_events` (a changed header says so, and says to delete the
  file). The fix is to delete the store and re-import from
  `data/raw/**`, which is why the importer must stay fully reproducible from the PDFs.
- **No file locking.** The API runs one import at a time (a lock in `api/app.py`), but a
  terminal `just import` at the same time as the Import button can still race on the temp-file
  replace. Both are started by the one user by hand.
