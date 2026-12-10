"""Turn a bank PDF into an anonymised text fixture.

Usage: python tools/make_fixture.py PDF OUT

Personal strings come from data/redact.txt (filled in by the user). The script prints only
status and counts. It never prints PDF text or the listed strings.
"""

import re
import sys
from pathlib import Path

from gibbon_finance.modules.ing import pdf as pdf_text

REDACT_FILE = Path("data/redact.txt")
PLACEHOLDER_LINE = re.compile(r"^<.*>$")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?\b")
IBAN_PLACEHOLDER = "DE00 0000 0000 0000 0000 00"
# The routing line printed on each page (`T_` and an id). Dropped by pattern, whatever the id is.
ROUTING_LINE = re.compile(r"^T_[0-9A-Z]+$", re.MULTILINE)


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(1)


def load_strings() -> list[str]:
    if not REDACT_FILE.exists():
        fail(f"{REDACT_FILE} is missing. Create it and fill in your personal strings.")
    lines = [line.strip() for line in REDACT_FILE.read_text(encoding="utf-8").splitlines()]
    placeholder_lines = [
        number for number, line in enumerate(lines, start=1) if PLACEHOLDER_LINE.match(line)
    ]
    if placeholder_lines:
        numbers = ", ".join(str(number) for number in placeholder_lines)
        fail(f"{REDACT_FILE}: replace the <...> placeholder lines {numbers} with real values.")
    strings = [line for line in lines if line and not line.startswith("#")]
    if not strings:
        fail(f"{REDACT_FILE} has no strings to redact. Fill it in.")
    return strings


def redact(text: str, strings: list[str]) -> str:
    # Longest first, so a full name is replaced before its parts.
    for string in sorted(strings, key=len, reverse=True):
        text = re.sub(re.escape(string), "REDACTED", text, flags=re.IGNORECASE)
    return ROUTING_LINE.sub("T_REDACTED", IBAN.sub(IBAN_PLACEHOLDER, text))


def leftovers(text: str, strings: list[str]) -> int:
    count = sum(len(re.findall(re.escape(string), text, flags=re.IGNORECASE)) for string in strings)
    count += sum(1 for match in IBAN.finditer(text) if match.group() != IBAN_PLACEHOLDER)
    return count


def main() -> None:
    if len(sys.argv) != 3:
        fail("usage: python tools/make_fixture.py PDF OUT")
    pdf_path, out_path = Path(sys.argv[1]), Path(sys.argv[2])

    strings = load_strings()
    text = redact(pdf_text.extract_text(pdf_path), strings)

    remaining = leftovers(text, strings)
    if remaining:
        fail(f"refused to write: {remaining} personal item(s) left. Add them to redact.txt.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    print(f"wrote {out_path} ({text.count(chr(10)) + 1} lines)")


if __name__ == "__main__":
    main()
