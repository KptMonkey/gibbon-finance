from pathlib import Path

import pytest

from gibbon_finance.core import files
from gibbon_finance.core.files import stage, write_atomically


def test_the_content_is_written_as_text_or_bytes(tmp_path: Path) -> None:
    write_atomically(tmp_path / "a.csv", "x,y\nä,1\n")
    write_atomically(tmp_path / "b.bin", b"\x00\xff")

    assert (tmp_path / "a.csv").read_bytes() == "x,y\nä,1\n".encode()
    assert (tmp_path / "b.bin").read_bytes() == b"\x00\xff"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["a.csv", "b.bin"]


def test_the_old_file_stays_and_no_temp_file_is_left_when_the_rename_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "a.json"
    target.write_text("old")

    def fail(src: object, dst: object) -> None:
        raise OSError("no")

    monkeypatch.setattr(files.os, "replace", fail)
    with pytest.raises(OSError):
        write_atomically(target, "new")

    assert list(tmp_path.iterdir()) == [target]
    assert target.read_text() == "old"


def test_stage_returns_a_hidden_temp_file_next_to_the_target(tmp_path: Path) -> None:
    tmp = stage(tmp_path / "sub" / "a.csv", "x")

    assert tmp.parent == tmp_path / "sub"
    assert tmp.name.startswith(".a.csv-") and tmp.suffix == ".tmp"
    assert tmp.read_text() == "x"
    assert not (tmp_path / "sub" / "a.csv").exists()
