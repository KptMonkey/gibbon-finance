import os
import time
from pathlib import Path

import pytest

from gibbon_finance.goals.config import IMAGE_NAME, GoalError
from gibbon_finance.goals.images import (
    MAX_IMAGE_BYTES,
    MEDIA_TYPES,
    image_path,
    prune,
    save_image,
    sniff,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"png body"
JPEG = b"\xff\xd8\xff\xe0" + b"jpeg body"
WEBP = b"RIFF\x10\x00\x00\x00WEBP" + b"webp body"


@pytest.mark.parametrize(("data", "extension"), [(PNG, "png"), (JPEG, "jpg"), (WEBP, "webp")])
def test_each_type_is_sniffed_and_saved(tmp_path: Path, data: bytes, extension: str) -> None:
    assert sniff(data) == extension

    name = save_image(tmp_path / "goal-images", data, MEDIA_TYPES[extension])

    assert IMAGE_NAME.fullmatch(name) and name.endswith(f".{extension}")
    assert (tmp_path / "goal-images" / name).read_bytes() == data
    # No temporary file is left.
    assert [path.name for path in (tmp_path / "goal-images").iterdir()] == [name]


@pytest.mark.parametrize(
    "data",
    [b"", b"hello", b"<svg xmlns='x'/>", b"GIF89a....", b"RIFF\x10\x00\x00\x00WAVEfmt "],
)
def test_other_content_is_rejected(tmp_path: Path, data: bytes) -> None:
    assert sniff(data) is None
    with pytest.raises(GoalError):
        save_image(tmp_path, data, "image/png")
    assert list(tmp_path.iterdir()) == []


def test_a_type_that_does_not_match_the_content_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(GoalError):
        save_image(tmp_path, JPEG, "image/png")
    assert list(tmp_path.iterdir()) == []


def test_the_size_limit(tmp_path: Path) -> None:
    largest = PNG + b"0" * (MAX_IMAGE_BYTES - len(PNG))

    assert save_image(tmp_path, largest, "image/png")
    with pytest.raises(GoalError, match="too large"):
        save_image(tmp_path, largest + b"0", "image/png")


def test_image_path_gives_only_existing_pictures(tmp_path: Path) -> None:
    folder = tmp_path / "goal-images"
    (tmp_path / "goal.json").write_text("{}", encoding="utf-8")
    name = save_image(folder, PNG, "image/png")

    assert image_path(folder, name) == folder / name
    assert image_path(folder, "../goal.json") is None
    assert image_path(folder, f"{'0' * 32}.png") is None


def age(path: Path, hours: int) -> None:
    then = time.time() - hours * 3600
    os.utime(path, (then, then))


def test_prune_keeps_the_listed_and_other_files(tmp_path: Path) -> None:
    kept = save_image(tmp_path, PNG, "image/png")
    dropped = save_image(tmp_path, JPEG, "image/jpeg")
    (tmp_path / "holiday.png").write_bytes(PNG)
    age(tmp_path / "holiday.png", 100)

    prune(tmp_path, [kept], [dropped], time.time() - 3600)

    assert not (tmp_path / dropped).exists()
    assert sorted(path.name for path in tmp_path.iterdir()) == sorted([kept, "holiday.png"])


def test_prune_keeps_a_fresh_unlisted_picture_and_removes_an_old_one(tmp_path: Path) -> None:
    fresh = save_image(tmp_path, PNG, "image/png")
    old = save_image(tmp_path, JPEG, "image/jpeg")
    age(tmp_path / old, 25)

    prune(tmp_path, [], [], time.time() - 24 * 3600)

    assert (tmp_path / fresh).exists()
    assert not (tmp_path / old).exists()


def test_prune_never_drops_a_listed_picture(tmp_path: Path) -> None:
    listed = save_image(tmp_path, PNG, "image/png")
    age(tmp_path / listed, 100)

    prune(tmp_path, [listed], [listed], time.time() - 3600)

    assert (tmp_path / listed).exists()


def test_prune_of_a_missing_folder_does_nothing(tmp_path: Path) -> None:
    prune(tmp_path / "goal-images", [], [], time.time())

    assert not (tmp_path / "goal-images").exists()
