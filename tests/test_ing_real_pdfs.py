from pathlib import Path

import pytest

from gibbon_finance.core.event import Event, EventType
from gibbon_finance.modules.ing import parse, parse_statement
from gibbon_finance.store import IDENTITY_FIELDS

REAL_ING_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "ing"
REAL_AUSZUG_DIR = REAL_ING_DIR / "auszug"

pytestmark = pytest.mark.real_data


def test_real_sample_trades_parse() -> None:
    pdfs = sorted(REAL_ING_DIR.rglob("*.pdf"))
    if not pdfs:
        pytest.skip("no real PDFs")

    by_id: dict[str, Event] = {}
    statements: list[Path] = []
    for index, pdf in enumerate(pdfs):
        # Only counts and types are asserted. Any exception (which could carry extracted PDF
        # text or the file name) is reported by index only, with no traceback, so a failure
        # never prints raw content.
        try:
            events = parse(pdf, pdf.name)
        except Exception as exc:
            pytest.fail(f"PDF #{index}: {type(exc).__name__}", pytrace=False)
        if events == []:
            statements.append(pdf)
            continue
        (event,) = events
        if event.type not in (EventType.BUY, EventType.SELL):
            pytest.fail(f"PDF #{index}: unexpected event type", pytrace=False)
        earlier = by_id.get(event.event_id)
        if earlier is not None:
            # Two PDFs for the same event_id are only acceptable as the same trade saved
            # twice under different file names: every field but source_file must match.
            mismatched = [f for f in IDENTITY_FIELDS if getattr(earlier, f) != getattr(event, f)]
            if mismatched:
                message = f"PDF #{index}: differs from an earlier PDF in {mismatched}"
                pytest.fail(message, pytrace=False)
        by_id[event.event_id] = event

    if REAL_AUSZUG_DIR.exists():
        assert len(statements) > 0
    for index, pdf in enumerate(statements):
        try:
            statement = parse_statement(pdf, pdf.name)
        except Exception as exc:
            pytest.fail(f"statement #{index}: {type(exc).__name__}", pytrace=False)
        if len(statement.positions) == 0:
            pytest.fail(f"statement #{index}: no positions", pytrace=False)
