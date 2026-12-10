"""ING bank PDF parsers. Verkauf (sell) and Kauf (buy, incl. Kauf aus Sparplan) are supported."""

import re
from pathlib import Path

from gibbon_finance.core.errors import UnsupportedDocumentError
from gibbon_finance.core.event import Event
from gibbon_finance.core.statement import Statement
from gibbon_finance.modules.ing import pdf as pdf_text
from gibbon_finance.modules.ing.depotauszug import parse_depotauszug
from gibbon_finance.modules.ing.kauf import parse_kauf
from gibbon_finance.modules.ing.verkauf import parse_verkauf

# Longest alternative first: "Kauf" would otherwise match the "Kauf aus Sparplan" prefix.
DOCUMENT_TYPE = re.compile(r"Wertpapierabrechnung\s+(Kauf aus Sparplan|Verkauf|Kauf)")
STATEMENT_TYPE = re.compile(r"Depotauszug per \d{2}\.\d{2}\.\d{4}|Jahresdepotauszug")


def parse_text(text: str, source_file: str) -> list[Event]:
    """Detect the document type and parse it. source_file must be a bare file name. A Depotauszug
    has no events: it is parsed and checked, so a statement the dashboard would reject fails here
    too, and the result is discarded."""
    if STATEMENT_TYPE.search(text) is not None:
        parse_depotauszug(text, source_file)
        return []
    match = DOCUMENT_TYPE.search(text)
    if match is None:
        raise UnsupportedDocumentError("Unknown ING document")
    if match.group(1) == "Verkauf":
        return [parse_verkauf(text, source_file)]
    return [parse_kauf(text, source_file)]


def parse(pdf: Path | bytes, source_file: str) -> list[Event]:
    """Extract the text of a PDF and parse it."""
    return parse_text(pdf_text.extract_text(pdf), source_file)


def parse_statement_text(text: str, source_file: str) -> Statement:
    """Detect a Depotauszug and parse it. source_file must be a bare file name."""
    if STATEMENT_TYPE.search(text) is None:
        raise UnsupportedDocumentError("Not an ING Depotauszug")
    return parse_depotauszug(text, source_file)


def parse_statement(pdf: Path | bytes, source_file: str) -> Statement:
    """Extract the text of a PDF and parse it as a Depotauszug."""
    return parse_statement_text(pdf_text.extract_text(pdf), source_file)
