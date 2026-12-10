from pydantic import BaseModel, ValidationError

from gibbon_finance.core.errors import invalid_fields


class Inner(BaseModel):
    qty: int


class Outer(BaseModel):
    name: str
    inner: Inner


def test_invalid_fields_names_the_failing_fields_and_never_the_values() -> None:
    try:
        Outer(name=["secret-value"], inner={"qty": "secret-text"})  # type: ignore[arg-type]
    except ValidationError as exc:
        text = invalid_fields(exc)

    assert text == "name, inner.qty"
    assert "secret" not in text
