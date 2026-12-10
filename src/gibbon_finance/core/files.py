"""Atomic file writes for the data folder."""

import os
import tempfile
from pathlib import Path


def stage(path: Path, content: str | bytes) -> Path:
    """Write the content to a temp file next to `path` and return the temp file. The caller
    renames it, or deletes it. A failure while writing deletes it and raises.

    The temp name is `.{name}-<random>.tmp`. The leading dot keeps it from matching a picture
    name, `*.csv` or `*.json`, so no reader or `prune` sees a half-written file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content.encode("utf-8") if isinstance(content, str) else content)
    except Exception:
        os.unlink(tmp_name)
        raise
    return Path(tmp_name)


def write_atomically(path: Path, content: str | bytes) -> None:
    """Replace the file with the content. A failure leaves the old file. Text is UTF-8 and its
    line endings are written as given."""
    tmp = stage(path, content)
    try:
        os.replace(tmp, path)
    except Exception:
        os.unlink(tmp)
        raise
