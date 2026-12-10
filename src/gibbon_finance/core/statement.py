import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class StatementPosition(BaseModel):
    """One ISIN's holding as printed on a depot statement."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    isin: str = Field(pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    name: str
    qty: Decimal = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    price: Decimal | None = Field(default=None, ge=0)
    market_value: Decimal | None = Field(default=None, ge=0)


class Statement(BaseModel):
    """A depot statement: the holdings a bank prints as of one date. The same row type for
    every source module."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    statement_id: str
    date: datetime.date
    positions: tuple[StatementPosition, ...]
    source_module: str
    source_file: str
