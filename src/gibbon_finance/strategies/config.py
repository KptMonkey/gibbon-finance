"""Strategies: named bundles of ETFs with target weights, in data/strategies.json.

The API writes this file. Nothing here computes a figure; `analytics.strategy` does, from a
`Strategy`. Weights and bands are `Decimal`, written as strings, never floats.
"""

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
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentKind
from gibbon_finance.market.securities import Security

MAX_STRATEGIES = 20
DEFAULT_BAND_PP = Decimal("5")
MIN_BAND_PP = Decimal("0.5")
MAX_BAND_PP = Decimal("50")
# The only asset class a member may have, as written in securities.csv.
ETF = "ETF"
# Why a security cannot be a member, as a code for the UI and the text of an error message.
MemberProblem = Literal["no_securities_row", "not_etf", "isin_changed"]
PROBLEM_TEXT: dict[MemberProblem, str] = {
    "no_securities_row": "no row in securities.csv",
    "not_etf": f"its asset_class in securities.csv is not {ETF}",
    "isin_changed": "its ISIN has changed; pick the new one",
}


class Member(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    isin: str = Field(pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    # The target share of the strategy's value, in percent.
    target_pct: Decimal = Field(gt=0, allow_inf_nan=False)


class Strategy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    name: str = Field(min_length=1, max_length=40)
    # How far, in percentage points, a member may drift from its target.
    band_pp: Decimal = Field(
        default=DEFAULT_BAND_PP, ge=MIN_BAND_PP, le=MAX_BAND_PP, allow_inf_nan=False
    )
    members: list[Member] = Field(min_length=1)

    @field_validator("members")
    @classmethod
    def _weights_add_up(cls, value: list[Member]) -> list[Member]:
        if sum(member.target_pct for member in value) != 100:
            raise ValueError("the target_pct values must add up to exactly 100")
        return value


class StrategiesFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal[1]
    strategies: list[Strategy] = Field(max_length=MAX_STRATEGIES)

    @model_validator(mode="after")
    def _unique(self) -> "StrategiesFile":
        ids: set[str] = set()
        names: set[str] = set()
        isins: set[str] = set()
        for i, strategy in enumerate(self.strategies):
            if strategy.id in ids:
                raise ValueError(f"strategies[{i}].id is used twice")
            if strategy.name.casefold() in names:
                raise ValueError(f"strategies[{i}].name is used twice")
            ids.add(strategy.id)
            names.add(strategy.name.casefold())
            for j, member in enumerate(strategy.members):
                if member.isin in isins:
                    raise ValueError(
                        f"strategies[{i}].members[{j}].isin is already in a strategy; "
                        "an ETF belongs to at most one"
                    )
                isins.add(member.isin)
        return self


class StrategiesError(Exception):
    """The strategies are invalid. Names keys and positions, never values."""


def parse_strategies(data: object) -> list[Strategy]:
    """Check the whole content of the file: `{"version": 1, "strategies": [...]}`."""
    try:
        return StrategiesFile.model_validate(data).strategies
    except ValidationError as exc:
        raise StrategiesError(describe(exc)) from None


def read_strategies(path: Path) -> list[Strategy]:
    """Read the strategies. A missing file means none, not an error."""
    path = Path(path)
    if not path.exists():
        return []
    return parse_strategies(read_json(path, StrategiesError))


def write_strategies(path: Path, strategies: Sequence[Strategy]) -> None:
    """Check the strategies, then replace the file atomically. A failure leaves the old file."""
    content = {"version": 1, "strategies": [item.model_dump(mode="json") for item in strategies]}
    parse_strategies(content)
    write_json(path, content)


def member_problem(
    isin: str, securities: dict[str, Security], adjustments: Sequence[Adjustment] = ()
) -> MemberProblem | None:
    """Why `isin` cannot be a member, or None. A renamed ISIN holds nothing any more, so it
    would look underweight for ever."""
    security = securities.get(isin)
    if security is None:
        return "no_securities_row"
    if security.asset_class != ETF:
        return "not_etf"
    if any(a.kind == AdjustmentKind.ISIN_CHANGE and a.isin == isin for a in adjustments):
        return "isin_changed"
    return None


def check_members(
    strategies: Sequence[Strategy],
    securities: dict[str, Security],
    adjustments: Sequence[Adjustment] = (),
) -> list[str]:
    """One line per member that cannot be one, naming its position."""
    return [
        f"strategies[{i}].members[{j}]: {PROBLEM_TEXT[problem]}"
        for i, strategy in enumerate(strategies)
        for j, member in enumerate(strategy.members)
        if (problem := member_problem(member.isin, securities, adjustments)) is not None
    ]
