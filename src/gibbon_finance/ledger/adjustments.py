import csv
import datetime
import io
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, ValidationInfo, field_validator

from gibbon_finance.core.errors import invalid_fields

COLUMNS = ["kind", "date", "isin", "new_isin", "ratio", "qty", "cost", "note"]


class AdjustmentKind(StrEnum):
    SPLIT = "split"
    ISIN_CHANGE = "isin_change"
    OPENING_LOT = "opening_lot"


class Adjustment(BaseModel):
    """A hand-kept correction for a history gap: a split, an ISIN change, or an opening lot
    the ledger has no buy event for."""

    # validate_default: the per-kind rules run for an omitted field too, not only for CSV cells.
    model_config = ConfigDict(frozen=True, extra="forbid", validate_default=True)

    kind: AdjustmentKind
    date: datetime.date
    isin: str = Field(pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    new_isin: str | None = Field(default=None, pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
    ratio: Decimal | None = Field(default=None, gt=0)
    qty: Decimal | None = Field(default=None, gt=0)
    cost: Decimal | None = Field(default=None, ge=0)
    note: str = Field(min_length=1)

    @field_validator("new_isin")
    @classmethod
    def _check_new_isin(cls, value: str | None, info: ValidationInfo) -> str | None:
        kind = info.data.get("kind")
        if kind == AdjustmentKind.ISIN_CHANGE:
            if value is None:
                raise ValueError("isin_change requires new_isin")
            if value == info.data.get("isin"):
                raise ValueError("isin_change requires new_isin to differ from isin")
        elif value is not None:
            raise ValueError(f"{kind} must not set new_isin")
        return value

    @field_validator("ratio")
    @classmethod
    def _check_ratio(cls, value: Decimal | None, info: ValidationInfo) -> Decimal | None:
        kind = info.data.get("kind")
        if kind == AdjustmentKind.SPLIT and value is None:
            raise ValueError("split requires ratio")
        if kind in (AdjustmentKind.OPENING_LOT,) and value is not None:
            raise ValueError(f"{kind} must not set ratio")
        return value

    @field_validator("qty")
    @classmethod
    def _check_qty(cls, value: Decimal | None, info: ValidationInfo) -> Decimal | None:
        kind = info.data.get("kind")
        if kind == AdjustmentKind.OPENING_LOT and value is None:
            raise ValueError("opening_lot requires qty")
        if kind != AdjustmentKind.OPENING_LOT and value is not None:
            raise ValueError(f"{kind} must not set qty")
        return value

    @field_validator("cost")
    @classmethod
    def _check_cost(cls, value: Decimal | None, info: ValidationInfo) -> Decimal | None:
        kind = info.data.get("kind")
        if kind == AdjustmentKind.OPENING_LOT and value is None:
            raise ValueError("opening_lot requires cost")
        if kind != AdjustmentKind.OPENING_LOT and value is not None:
            raise ValueError(f"{kind} must not set cost")
        return value


class AdjustmentsError(Exception):
    """A stored adjustment row is invalid. Names the line number and the field, never the value."""


def read_adjustments(path: Path) -> list[Adjustment]:
    """Read the adjustments file. A missing file means no adjustments, not an error."""
    path = Path(path)
    if not path.exists():
        return []
    adjustments = []
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        # The message of this error would quote bytes of the file.
        raise AdjustmentsError(f"{path.name}: not UTF-8 text") from None
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames != COLUMNS:
        raise AdjustmentsError("Unexpected header")
    for line_number, row in enumerate(reader, start=2):
        if None in row:
            raise AdjustmentsError(f"Line {line_number}: too many cells")
        data = {key: (None if value == "" else value) for key, value in row.items()}
        try:
            adjustments.append(Adjustment(**data))
        except ValidationError as exc:
            raise AdjustmentsError(
                f"Line {line_number}: invalid value for {invalid_fields(exc)}"
            ) from None
    return adjustments
