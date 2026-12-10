import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class EventType(StrEnum):
    BUY = "buy"
    SELL = "sell"
    DIVIDEND = "dividend"


class Event(BaseModel):
    """One parsed transaction. The same row type for every source module."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: str
    type: EventType
    date: datetime.date
    # Execution time, when the source prints it. Orders same-day events in the ledger.
    time: datetime.time | None = None
    isin: str = Field(pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    name: str
    qty: Decimal = Field(gt=0)
    price: Decimal = Field(ge=0)
    gross_amount: Decimal = Field(ge=0)
    fee: Decimal = Field(default=Decimal("0"), ge=0)
    kapst: Decimal = Field(default=Decimal("0"), ge=0)
    soli: Decimal = Field(default=Decimal("0"), ge=0)
    withholding_tax: Decimal = Field(default=Decimal("0"), ge=0)
    net_amount: Decimal = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    venue: str | None = None
    realized_gain_ing: Decimal | None = None
    source_module: str
    source_file: str
