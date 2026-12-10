from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydantic import ValidationError

    from gibbon_finance.core.checks import Check


class ParseError(Exception):
    """The document could not be parsed. Parsers never guess; they raise this."""


class UnsupportedDocumentError(ParseError):
    """A known document type we do not parse yet, or an unknown document."""


class ChecksumError(Exception):
    """A parsed event fails one or more checksums."""

    def __init__(self, checks: list[Check]) -> None:
        self.checks = checks
        failed = ", ".join(check.name for check in checks if not check.ok)
        super().__init__(f"checksum mismatch: {failed}")


def invalid_fields(exc: ValidationError) -> str:
    """The names of the failing fields of a model, joined by commas, without the values."""
    return ", ".join(".".join(str(part) for part in err["loc"]) for err in exc.errors())
