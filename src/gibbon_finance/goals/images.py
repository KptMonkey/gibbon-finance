"""The user's goal pictures: files in data/goal-images/ under names the server chose.

A file is accepted by its first bytes, not by its name. Nothing here decodes a picture.
"""

import uuid
from collections.abc import Collection
from pathlib import Path

from gibbon_finance.core.files import write_atomically
from gibbon_finance.goals.config import IMAGE_NAME, GoalError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
# An upload that no saved goal lists is deleted at the next save after this long.
UPLOAD_TTL_SECONDS = 24 * 60 * 60
# By file extension. SVG is left out on purpose: it can carry script.
MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def sniff(data: bytes) -> str | None:
    """The extension of the picture type the bytes start like, or None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def save_image(folder: Path, data: bytes, media_type: str) -> str:
    """Write the picture under a new name, atomically, and return the name. Raises `GoalError`
    for a picture that is too large, of another type, or not what `media_type` says."""
    if len(data) > MAX_IMAGE_BYTES:
        raise GoalError("the picture is too large")
    extension = sniff(data)
    if extension is None or MEDIA_TYPES[extension] != media_type:
        raise GoalError("the picture is not of the sent type")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{extension}"
    # The temporary name starts with a dot, so it does not match IMAGE_NAME and `prune` never
    # sees a half-written file.
    write_atomically(folder / name, data)
    return name


def image_path(folder: Path, name: str) -> Path | None:
    """The file of a picture. None for a name that is not one, or without a file."""
    if IMAGE_NAME.fullmatch(name) is None:
        return None
    path = Path(folder) / name
    return path if path.is_file() else None


def prune(folder: Path, keep: Collection[str], drop: Collection[str], older_than: float) -> None:
    """Delete the pictures in `drop` that are not in `keep`, and any other unlisted picture last
    changed before `older_than` (a timestamp). A picture another tab uploaded a moment ago is
    neither listed nor dropped, so it stays. A file with another kind of name is never touched."""
    folder = Path(folder)
    if not folder.is_dir():
        return
    for path in folder.iterdir():
        if IMAGE_NAME.fullmatch(path.name) is None or path.name in keep or not path.is_file():
            continue
        try:
            stale = path.stat().st_mtime < older_than
        except FileNotFoundError:
            continue
        if stale or path.name in drop:
            path.unlink(missing_ok=True)
