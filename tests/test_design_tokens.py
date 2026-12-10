import re
from pathlib import Path

import pytest

TOKENS = Path(__file__).parent.parent / "web" / "src" / "lib" / "styles" / "tokens.css"

LIGHT_START = ":root {"
DARK_SYSTEM_START = ":root:not([data-theme='light']) {"
DARK_EXPLICIT_START = ":root[data-theme='dark'] {"

TEXT_TOKENS = ["ink", "ink-2", "ink-3", "accent-text", "gain", "loss", "warn", "critical"]
TEXT_BACKGROUNDS = ["page", "surface-1", "surface-2"]
MARK_TOKENS = [
    "accent-line",
    "context-line",
    "chart-reference",
    "series-1",
    "series-2",
    "series-3",
    "series-4",
    "series-5",
    "series-6",
    "series-7",
    "series-other",
]
MARK_BACKGROUNDS = ["page", "surface-1"]


def block(css: str, start: str) -> str:
    """The body of the rule that opens with `start`, up to its closing brace."""
    begin = css.index(start) + len(start)
    return css[begin : css.index("}", begin)]


def colours(body: str) -> dict[str, str]:
    return {
        name: value.lower()
        for name, value in re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", body)
    }


def luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground: str, background: str) -> float:
    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@pytest.fixture(scope="module")
def themes() -> dict[str, dict[str, str]]:
    css = TOKENS.read_text(encoding="utf-8")
    return {
        "light": colours(block(css, LIGHT_START)),
        "dark": colours(block(css, DARK_EXPLICIT_START)),
    }


def test_both_dark_blocks_are_identical() -> None:
    css = TOKENS.read_text(encoding="utf-8")
    system = block(css, DARK_SYSTEM_START)
    explicit = block(css, DARK_EXPLICIT_START)

    def normalised(body: str) -> list[str]:
        return [line.strip() for line in body.splitlines() if line.strip()]

    assert normalised(system) == normalised(explicit)


def test_dark_overrides_every_colour_of_light(themes: dict[str, dict[str, str]]) -> None:
    assert themes["dark"].keys() == themes["light"].keys()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_contrast(theme: str, themes: dict[str, dict[str, str]]) -> None:
    colour = themes[theme]
    failures = [
        f"{token} on {background}: {contrast(colour[token], colour[background]):.2f}"
        for token in TEXT_TOKENS
        for background in TEXT_BACKGROUNDS
        if contrast(colour[token], colour[background]) < 4.5
    ]
    assert failures == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_accent_pairs(theme: str, themes: dict[str, dict[str, str]]) -> None:
    colour = themes[theme]
    assert contrast(colour["on-accent"], colour["accent"]) >= 4.5
    assert contrast(colour["ink"], colour["accent-soft"]) >= 4.5


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_mark_contrast(theme: str, themes: dict[str, dict[str, str]]) -> None:
    colour = themes[theme]
    failures = [
        f"{token} on {background}: {contrast(colour[token], colour[background]):.2f}"
        for token in MARK_TOKENS
        for background in MARK_BACKGROUNDS
        if contrast(colour[token], colour[background]) < 3
    ]
    assert failures == []
