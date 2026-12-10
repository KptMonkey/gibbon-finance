"""Exposure: the country and sector shares of each ETF, typed by hand, in data/exposure.json.

The API writes this file. Nothing here computes a figure; `analytics.exposure` does, from a
`Fund`. Shares are `Decimal` percent, written as strings, never floats.
"""

import datetime
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from gibbon_finance.core.jsonfile import describe, read_json, write_json

# The eleven GICS sectors, and `Other`. A fixed list keeps funds comparable.
SECTORS = (
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Energy",
    "Financials",
    "Health Care",
    "Industrials",
    "Information Technology",
    "Materials",
    "Real Estate",
    "Utilities",
    "Other",
)
# The chart's own row for holdings without data. A share of that name would be a second one.
NO_DATA = "No data"
MAX_FUNDS = 100
MAX_SHARES = 100


class Share(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    # A country as the user writes it, or a sector of `SECTORS`.
    name: str = Field(min_length=1, max_length=40)
    pct: Decimal = Field(gt=0, le=100, allow_inf_nan=False)


class Fund(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    isin: str = Field(pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    # The date of the factsheet the shares were copied from.
    as_of: datetime.date
    # What is not listed, up to 100, counts as `Other`. An empty list means not entered.
    countries: list[Share] = Field(default_factory=list, max_length=MAX_SHARES)
    sectors: list[Share] = Field(default_factory=list, max_length=MAX_SHARES)

    @field_validator("countries", "sectors")
    @classmethod
    def _once_and_at_most_all(cls, value: list[Share]) -> list[Share]:
        if len({share.name.casefold() for share in value}) != len(value):
            raise ValueError("a name is listed twice")
        if any(share.name.casefold() == NO_DATA.casefold() for share in value):
            raise ValueError(f'"{NO_DATA}" is a reserved name')
        if sum(share.pct for share in value) > 100:
            raise ValueError("the pct values must not add up to more than 100")
        return value

    @field_validator("sectors")
    @classmethod
    def _known_sectors(cls, value: list[Share]) -> list[Share]:
        for i, share in enumerate(value):
            if share.name not in SECTORS:
                raise ValueError(f"entry {i} is not one of the sector names")
        return value


class ExposureFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal[1]
    funds: list[Fund] = Field(max_length=MAX_FUNDS)

    @model_validator(mode="after")
    def _one_per_isin(self) -> "ExposureFile":
        isins: set[str] = set()
        for i, fund in enumerate(self.funds):
            if fund.isin in isins:
                raise ValueError(f"funds[{i}].isin is listed twice")
            isins.add(fund.isin)
        return self


class ExposureError(Exception):
    """The exposure data is invalid. Names keys and positions, never values."""


def parse_exposure(data: object) -> list[Fund]:
    """Check the whole content of the file: `{"version": 1, "funds": [...]}`."""
    try:
        return ExposureFile.model_validate(data).funds
    except ValidationError as exc:
        raise ExposureError(describe(exc)) from None


def read_exposure(path: Path) -> list[Fund]:
    """Read the data. A missing file means none, not an error."""
    path = Path(path)
    if not path.exists():
        return []
    return parse_exposure(read_json(path, ExposureError))


def write_exposure(path: Path, funds: Sequence[Fund]) -> None:
    """Check the data, then replace the file atomically. A failure leaves the old file."""
    content = {"version": 1, "funds": [item.model_dump(mode="json") for item in funds]}
    parse_exposure(content)
    write_json(path, content)
