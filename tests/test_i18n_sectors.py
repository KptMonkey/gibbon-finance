"""The UI translates the sector names by the server's own names, so both dictionaries must have
exactly the keys of `SECTORS`. The type check cannot see the Python list."""

import re
from pathlib import Path

import pytest

from gibbon_finance.exposure.config import SECTORS

I18N = Path(__file__).resolve().parents[1] / "web" / "src" / "lib" / "i18n"


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_sector_has_a_name_in_the_dictionary(language: str) -> None:
    text = (I18N / f"{language}.ts").read_text(encoding="utf-8")
    block = re.search(r"^\tsectors: \{\n(.*?)^\t\}", text, re.MULTILINE | re.DOTALL)
    assert block is not None

    keys = re.findall(r"^\t\t'?([A-Za-z ]+?)'?:", block.group(1), re.MULTILINE)

    assert sorted(keys) == sorted(SECTORS)
