from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pdfplumber

from gibbon_finance.core.errors import ParseError


def extract_text(pdf: Path | bytes) -> str:
    """Return the text of all pages, one line per printed line. Raises ParseError if unreadable."""
    source = BytesIO(pdf) if isinstance(pdf, bytes) else pdf
    try:
        with pdfplumber.open(source) as doc:
            return "\n".join(page.extract_text() or "" for page in doc.pages)
    except Exception:
        # Drop the chained error: pdfminer messages can contain PDF content.
        raise ParseError("Could not read PDF") from None
