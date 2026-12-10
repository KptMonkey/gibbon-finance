from gibbon_finance.core.event import Event, EventType
from gibbon_finance.modules.ing.settlement import parse_settlement


def parse_kauf(text: str, source_file: str) -> Event:
    """Parse one ING buy document (Kauf, incl. Sparplan). Raises ParseError or ChecksumError."""
    return parse_settlement(text, source_file, EventType.BUY, "debit")
