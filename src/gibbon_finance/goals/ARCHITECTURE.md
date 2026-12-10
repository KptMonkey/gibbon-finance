# goals

## Purpose
`goals` reads and writes what the user is saving for: `data/goal.json` and the user's pictures in
`data/goal-images/`. The file holds a target amount, an optional target date, the inputs of the
projection (rate, monthly contribution, years, inflation) and the ordered list of picture names.

It does not compute anything. Progress, which picture shows, and the projection are pure functions
in `analytics.goal`, which take a `Goal`. It does not read the portfolio, and it has no network
code.

## Interface
- `config.py`
  - `Goal(target, target_date, rate_pct, monthly, years, inflation_pct, images)`: a frozen
    pydantic model, `extra="forbid"`. Only `target` is required.
  - `parse_goal(data) -> Goal`: checks the whole content of the file, `version` included.
  - `read_goal(path) -> Goal | None`: `None` for a missing file. Raises `GoalError`.
  - `write_goal(path, goal)`: checks, then replaces the file atomically.
  - `GoalError`: names keys and positions, never values.
  - `IMAGE_NAME` (32 hex characters, then `.png`, `.jpg` or `.webp`), `MAX_IMAGES = 20`,
    `MAX_YEARS = 50`, `DEFAULT_YEARS = 20`.
- `images.py`
  - `sniff(data) -> str | None`: `png`, `jpg` or `webp`, from the first bytes.
  - `save_image(folder, data, media_type) -> name`: raises `GoalError` for more than
    `MAX_IMAGE_BYTES` (5 MB), another type, or content that is not what `media_type` says.
  - `image_path(folder, name) -> Path | None`: `None` for a name that is not `IMAGE_NAME`, or
    without a file.
  - `UPLOAD_TTL_SECONDS` (one day) and `prune(folder, keep, drop, older_than)`: deletes the
    pictures in `drop` that are not in `keep`, and any other unlisted picture last changed before `older_than`.
  - `MEDIA_TYPES`: the media type of each extension.

The file (money and percentages are strings):

```json
{
  "version": 1,
  "target": "500000",
  "target_date": "2040-12-31",
  "rate_pct": null,
  "monthly": "300",
  "years": 20,
  "inflation_pct": "2",
  "images": ["0123456789abcdef0123456789abcdef.jpg"]
}
```

| Key | Rule |
|---|---|
| `version` | required, `1` |
| `target` | required, above 0 |
| `target_date` | optional |
| `rate_pct` | optional: yearly rate of the base case, above -100 and up to 100 |
| `monthly` | contribution at each month end, 0 or more (default 0) |
| `years` | whole years from 1 to 50 (default 20) |
| `inflation_pct` | optional: 0 or more and below 100 |
| `images` | at most 20 names, each once, in display order (default none) |

## How it works
1. The user edits the goal on Config → Goal. The API writes the file through
   `gibbon_finance.dashboard.save_goal`.
2. `read_goal` returns `None` when the file does not exist. Otherwise it parses the JSON, floats
   as `Decimal`, so money stays exact, and the model checks every key.
3. A picture is uploaded first and gets a new name from the server. It belongs to the goal only
   once a saved `goal.json` lists it. `save_goal` refuses a name without a file, reads the previous goal, writes the file,
   then prunes (see the invariants below).
4. `gibbon_finance.dashboard.load` passes the `Goal` to `analytics.goal`. It catches `GoalError` and puts
   the message, after the file's name, in `Dashboard.goal_error`: a broken optional file must not take down the rest of
   the dashboard. With a `goal.toml` and no `goal.json`, `goal_error` says that the old file is no
   longer read.

## Decisions and reasons
- **JSON, written by the app.** The same shape as the strategies and exposure files, through the
  same `core.jsonfile` helpers. There is no TOML writer in the standard library.
- **Pictures as files, not inside the JSON.** Base64 would make every dashboard read carry them.
- **The server chooses the name.** No part of a path comes from the user, and a name is never
  reused.
- **Type by magic bytes.** Enough to keep out other files without an imaging library. SVG is not
  accepted: it can carry script.
- **Its own package.** A goal is neither market data nor a ledger fact, and `analytics` must stay
  free of file I/O.
- **The amounts are bounded:** `target` from `MIN_TARGET` (0.01) to `MAX_TARGET`
  (1 000 000 000 000) and `monthly` at most `MAX_MONTHLY` (10 000 000). A target of 1e-30 made the
  progress percentage too long to round, and the whole dashboard a 500. A `goal.json` outside a
  bound becomes `goal_error`, and the user enters it again. The editor checks the same three
  numbers (its money pattern allows the 13 digits of `MAX_TARGET`). The bounds do not cover the
  projection: its rates can come from the user's own years, so `analytics.goal` holds every
  projected value at a ceiling of 1e20.
- **Errors name the key, never the value.** Same rule as every other reader. The goal is the most
  private number in the project.

## Invariants and gotchas
- Nothing here imports `ledger`, `market` or `analytics`. `analytics.goal` may import `Goal`.
- `data/goal.json` and `data/goal-images/` are gitignored with the rest of `data/`. The pictures
  are personal data. A synthetic copy sits in `tests/fixtures/demo/`.
- **What a save deletes:** the pictures the previous `goal.json` listed and the new one does not,
  and unlisted pictures last changed more than `UPLOAD_TTL_SECONDS` (24 h) ago. An unlisted
  picture younger than that is kept: it is probably another tab's upload that was not saved yet.
  So an abandoned upload stays up to a day, until the next save after that.
- The API holds a lock around `save_goal`, so two saves cannot read each other's file as the
  previous goal.
- `prune` touches only files named like `IMAGE_NAME`.

## How to extend
- **A new setting:** add a field with a default and its limits to `Goal`, to the API's
  `GoalSettings` and to the editor. Old files stay valid. Then use it in `analytics.goal` and
  document it above.
- **A new picture type:** add its extension to `IMAGE_NAME` and `MEDIA_TYPES`, its first bytes to
  `sniff`, and the type to the editor's file input.

## Known gaps
- One goal only. There is no list of goals and no per-goal contribution.
- The contribution is typed. It is not detected from savings plans in the events.
- There is no way to delete the goal in the app; delete `data/goal.json` by hand.
- Pictures are kept as uploaded: no resizing, no check that they decode. HEIC is rejected.
- A `goal.toml` is not migrated.
