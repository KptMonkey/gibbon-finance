import re
from decimal import Decimal

from gibbon_finance.core.errors import ParseError
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.numbers import parse_de_decimal
from gibbon_finance.modules.ing.fields import NUM
from gibbon_finance.modules.ing.settlement import parse_settlement

GAIN = re.compile(rf"Veräußerungs(gewinn|verlust) nach Differenzmethode\s+({NUM})\s+EUR")


def parse_verkauf(text: str, source_file: str) -> Event:
    """Parse one ING sell document. Raises ParseError or ChecksumError; never guesses."""
    return parse_settlement(text, source_file, EventType.SELL, "credit", _realized_gain)


def _realized_gain(lines: list[str]) -> Decimal | None:
    match = next((found for line in lines if (found := GAIN.match(line))), None)
    if match is None:
        return None
    label, realized = match.group(1), parse_de_decimal(match.group(2))
    if (label == "gewinn" and realized < 0) or (label == "verlust" and realized > 0):
        raise ParseError("Sign of Veräußerungs<…> does not match its label")
    return realized
