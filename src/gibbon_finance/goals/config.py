"""The goal: the amount the user wants to reach, their pictures, and the inputs of the projection.

The user edits it on the Config page; the API writes it to data/goal.json. Nothing here computes a
projection; `analytics.goal` does, from a `Goal`. Money is read as `Decimal`, never as a float.
"""

import datetime
import re
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from gibbon_finance.core.jsonfile import describe, read_json, write_json

MAX_IMAGES = 20
MAX_YEARS = 50
DEFAULT_YEARS = 20
# Bounds on the typed numbers, so the figures computed from them stay readable: the smallest target
# still gives a percentage of a few digits. The editor (`GoalEditor.svelte`) checks the same three.
MIN_TARGET = Decimal("0.01")
MAX_TARGET = Decimal("1000000000000")
MAX_MONTHLY = Decimal("10000000")
# A name the server chose for an uploaded picture. Anything else never reaches the file system.
IMAGE_NAME = re.compile(r"[0-9a-f]{32}\.(png|jpg|webp)")


class Goal(BaseModel):
    """The contents of goal.json without `version`. Only `target` is required."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    target: Decimal = Field(ge=MIN_TARGET, le=MAX_TARGET, allow_inf_nan=False)
    target_date: datetime.date | None = None
    # The yearly rate of the base case; without it the user's own returns are used.
    rate_pct: Decimal | None = Field(default=None, gt=-100, le=100, allow_inf_nan=False)
    monthly: Decimal = Field(default=Decimal(0), ge=0, le=MAX_MONTHLY, allow_inf_nan=False)
    years: int = Field(default=DEFAULT_YEARS, ge=1, le=MAX_YEARS)
    inflation_pct: Decimal | None = Field(default=None, ge=0, lt=100, allow_inf_nan=False)
    # File names in goal-images/, in display order.
    images: list[str] = Field(default_factory=list, max_length=MAX_IMAGES)

    @field_validator("images")
    @classmethod
    def _valid_names_once(cls, value: list[str]) -> list[str]:
        for i, name in enumerate(value):
            if IMAGE_NAME.fullmatch(name) is None:
                raise ValueError(f"entry {i} is not a valid image name")
        if len(set(value)) != len(value):
            raise ValueError("an image is listed twice")
        return value


class GoalFile(Goal):
    version: Literal[1]


class GoalError(Exception):
    """The goal data is invalid. Names keys and positions, never values."""


def parse_goal(data: object) -> Goal:
    """Check the whole content of the file: `{"version": 1, "target": ..., ...}`."""
    try:
        parsed = GoalFile.model_validate(data)
    except ValidationError as exc:
        raise GoalError(describe(exc)) from None
    return Goal.model_validate(parsed.model_dump(exclude={"version"}))


def read_goal(path: Path) -> Goal | None:
    """Read the goal. A missing file means no goal, not an error."""
    path = Path(path)
    if not path.exists():
        return None
    return parse_goal(read_json(path, GoalError))


def write_goal(path: Path, goal: Goal) -> None:
    """Check the data, then replace the file atomically. A failure leaves the old file."""
    content = {"version": 1, **goal.model_dump(mode="json")}
    parse_goal(content)
    write_json(path, content)
