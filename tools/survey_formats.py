"""Survey the layouts of a folder of ING PDFs, without printing document content.

Usage: python tools/survey_formats.py DIR [--limit N]

It answers one question before an iteration is planned: how many distinct document layouts
are in this folder, and which fixture do I need for each? It does not parse values.

What it prints, and nothing else:
- names from the LABELS whitelist below (fixed German label words, no values),
- for an unrecognised *money* line: a sanitised label stem (letters only, no digits, no
  amounts, max 4 words), redacted through data/redact.txt and dropped if anything is left,
- the values of Handelsplatz and the currency codes (small fixed enums the parser stores),
- the number of decimal digits of the quantity, never the quantity,
- counts, and one example file name per group, redacted the same way.

Unrecognised lines that carry no amount (address blocks, footers) are counted, never printed.
"""

import re
import sys
from collections import Counter
from pathlib import Path

from make_fixture import leftovers as personal_leftovers
from make_fixture import load_strings, redact

from gibbon_finance.core.errors import ParseError
from gibbon_finance.modules.ing import pdf as pdf_text

# A German amount as printed, e.g. "1.000,00", "45,005", "70".
NUM = r"-?[\d.]+(?:,\d+)?"

# Known label words. A line is "recognised" when one of these matches its start. The names are
# what the report prints, so two spellings of the same thing get two entries on purpose.
LABELS: list[tuple[str, str]] = [
    ("Wertpapierabrechnung", r"Wertpapierabrechnung\b"),
    ("Ordernummer", r"Ordernummer\b"),
    ("ISIN (WKN)", r"ISIN \(WKN\)"),
    ("Wertpapierbezeichnung", r"Wertpapierbezeichnung\b"),
    ("Nominale Stück", r"Nominale\s+Stück\b"),
    ("Nominale (other)", r"Nominale\b"),
    ("Kurs", r"Kurs\s+[A-Z]{3}\b"),
    ("Ausführungskurs", r"Ausführungskurs\b"),
    ("Handelsplatz", r"Handelsplatz\s+\D"),
    ("Handelsplatzgebühr", r"Handelsplatzgebühr\b"),
    ("Ausführungstag / -zeit", r"Ausführungstag / -zeit\b"),
    ("Ausführungstag", r"Ausführungstag\b"),
    ("Kurswert", r"Kurswert\b"),
    ("Provision", r"Provision\b"),
    ("Rabatt", r"Rabatt\b"),
    ("Fremdspesen", r"Fremdspesen\b"),
    ("Maklercourtage", r"Maklercourtage\b"),
    ("Transaktionsentgelt", r"Transaktionsentgelt\b"),
    ("Zwischensumme", r"Zwischensumme\b"),
    ("Stückzinsen", r"Stückzinsen\b"),
    ("Devisenkurs", r"Devisenkurs\b"),
    ("Kapitalertragsteuer", r"Kapitalertragsteuer\b"),
    ("Solidaritätszuschlag", r"Solidaritätszuschlag\b"),
    ("Kirchensteuer", r"Kirchensteuer\b"),
    ("Quellensteuer", r"(angerechn\.\s+ausl\.\s+)?Quellensteuer\b|angerechn\. ausl\. QuSt"),
    ("Verrechnungstopf", r"Verrechnungstopf\b"),
    ("Veräußerungsgewinn", r"Veräußerungsgewinn\b"),
    ("Endbetrag zu Ihren Lasten", r"Endbetrag zu Ihren Lasten\b"),
    ("Endbetrag zu Ihren Gunsten", r"Endbetrag zu Ihren Gunsten\b"),
    ("Ausmachender Betrag", r"Ausmachender Betrag\b"),
    ("Sparplan", r"Sparplan\b"),
    ("Depotinhaber", r"Depotinhaber\b"),
    ("Direkt-Depot Nr.", r"Direkt-Depot Nr\.|Depotnummer\b"),
    ("Abrechnungs-IBAN", r"Abrechnungs-IBAN\b"),
    ("Valuta", r"Valuta\b"),
    ("Datum", r"Datum\b"),
    ("Seite", r"Seite\s+\d"),
    ("Wertpapiere zugunsten", r"Wertpapiere\s+zugunsten\b|Girosammelverwahrung\b"),
    ("footer: ING-DiBa", r"ING-DiBa AG\b"),
    ("footer: contact", r"BeiFragen|Antworten\.Oder|www\.ing\.de|info@ing\.de"),
    ("footer: doc id", r"T_[A-Z0-9]{8,}$"),
    ("footer: salutation", r"(Herrn|Frau|Firma)$"),
]
COMPILED = [(name, re.compile(pattern)) for name, pattern in LABELS]

# A line that carries an amount. Only these get their stem printed when unrecognised.
MONEY_LINE = re.compile(rf"[A-Z]{{3}}\s+{NUM}\s*$|{NUM}\s+(EUR|USD|CHF|GBP)\s*$")
# The whole title, not just its first word: "Kauf aus Sparplan" is its own document variant.
TITLE = re.compile(r"Wertpapierabrechnung\s+(.+)")
QTY = re.compile(rf"Nominale\s+Stück\s+({NUM})")
YEAR = re.compile(r"Ausführungstag / -zeit\s+\d{2}\.\d{2}\.(\d{4})")
VENUE = re.compile(r"Handelsplatz\s+(\D.*)")
CURRENCY = re.compile(r"Kurswert\s+([A-Z]{3})")
# Words allowed in a printed stem: letters and German letters only.
STEM_WORD = re.compile(r"^[A-Za-zÄÖÜäöüß./-]+$")


def label_of(line: str) -> str | None:
    for name, pattern in COMPILED:
        if pattern.match(line):
            return name
    return None


def stem(line: str, strings: list[str]) -> str:
    """A printable label stem of an unrecognised money line: letters only, max 4 words.

    Redaction runs on the whole line first. Truncating first would cut a multi-word personal
    string into parts that no longer match it, and the part would be printed.
    """
    line = redact(line, strings)
    if "REDACTED" in line or personal_leftovers(line, strings):
        return "(dropped: line held a redacted string)"
    words: list[str] = []
    for word in line.split():
        if not STEM_WORD.match(word) or len(words) == 4:
            break
        words.append(word)
    text = " ".join(words)[:40]
    return f"{text} ..." if text else "(dropped: no label words)"


def survey_file(path: Path, strings: list[str]) -> dict | None:
    try:
        text = pdf_text.extract_text(path)
    except ParseError:
        return None

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    labels: set[str] = set()
    unknown_stems: list[str] = []
    unknown_plain = 0
    previous = "(start of document)"
    in_footer = False
    for line in lines:
        name = label_of(line)
        if name:
            labels.add(name)
            previous = name
            in_footer = in_footer or name.startswith("footer:")
        elif in_footer:
            # The address block lives here. Its lines are personal and are only counted.
            unknown_plain += 1
        elif MONEY_LINE.search(line):
            # The preceding label says where the line sits, without printing its neighbours.
            unknown_stems.append(f"{stem(line, strings)}   [after: {previous}]")
        else:
            unknown_plain += 1

    title = next((m.group(1) for line in lines if (m := TITLE.search(line))), "(none)")
    qty = next((m.group(1) for line in lines if (m := QTY.match(line))), None)
    venues = [m.group(1).strip() for line in lines if (m := VENUE.match(line))]
    currencies = [m.group(1) for line in lines if (m := CURRENCY.match(line))]

    # The cost block is what breaks a parser: every line between gross and net must be known.
    cost_block: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("Kurswert"):
            inside = True
            continue
        if line.startswith("Endbetrag") or line.startswith("Ausmachender Betrag"):
            inside = False
        if inside:
            cost_block.append(label_of(line) or stem(line, strings))

    return {
        "file": path.name,
        "title": title,
        "year": next((m.group(1) for line in lines if (m := YEAR.match(line))), None),
        "labels": labels,
        "cost_block": tuple(cost_block),
        "qty_decimals": len(qty.split(",")[1]) if qty and "," in qty else 0,
        "qty_found": qty is not None,
        "venues": venues,
        "currencies": currencies,
        "unknown_stems": unknown_stems,
        "unknown_plain": unknown_plain,
    }


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    limit = next((int(a.split("=")[1]) for a in sys.argv[1:] if a.startswith("--limit=")), None)
    if len(args) != 1:
        print("usage: python tools/survey_formats.py DIR [--limit=N]", file=sys.stderr)
        sys.exit(1)

    strings = load_strings()
    paths = sorted(Path(args[0]).rglob("*.pdf"))[:limit]
    if not paths:
        print(f"no PDFs under {args[0]}", file=sys.stderr)
        sys.exit(1)

    results = [(path, survey_file(path, strings)) for path in paths]
    unreadable = [path for path, result in results if result is None]
    surveys = [result for _, result in results if result is not None]

    print(f"{len(paths)} PDF(s) under {args[0]}, {len(unreadable)} unreadable")

    groups: dict[tuple, list[dict]] = {}
    for survey in surveys:
        key = (survey["title"], tuple(sorted(survey["labels"])), survey["cost_block"])
        groups.setdefault(key, []).append(survey)

    ranked = sorted(groups.items(), key=lambda item: len(item[1]), reverse=True)
    core = set(ranked[0][0][1]) if ranked else set()

    print(f"\n{len(ranked)} distinct layout(s). Labels common to the largest group:")
    print("  " + ", ".join(sorted(core)))

    for index, ((title, labels, cost_block), members) in enumerate(ranked, start=1):
        example = redact(members[0]["file"], strings)
        print(f"\n--- layout {index}: {len(members)} file(s), title 'Wertpapierabrechnung {title}'")
        print(f"    cost block : {' | '.join(cost_block) or '(empty)'}")
        extra, missing = set(labels) - core, core - set(labels)
        if extra:
            print(f"    extra      : {', '.join(sorted(extra))}")
        if missing:
            print(f"    missing    : {', '.join(sorted(missing))}")
        years = sorted({member["year"] for member in members if member["year"]})
        print(f"    years       : {years[0]}–{years[-1]}" if years else "    years       : (none)")
        print(f"    example     : {example}")
        # One example per quantity shape: a fractional quantity is a different parse case.
        print("    by qty decimals (a fixture is needed per bucket):")
        buckets: dict[int, list[dict]] = {}
        for member in members:
            buckets.setdefault(member["qty_decimals"], []).append(member)
        for digits, bucket in sorted(buckets.items()):
            name = redact(bucket[0]["file"], strings)
            print(f"      {digits} dp: {len(bucket):4d} file(s)  e.g. {name}")

    print("\nAggregates over all files")
    print(f"  Handelsplatz : {dict(Counter(v for s in surveys for v in s['venues']))}")
    print(f"  currencies   : {dict(Counter(c for s in surveys for c in s['currencies']))}")
    print(f"  no qty line  : {sum(1 for s in surveys if not s['qty_found'])} file(s)")
    unknown = Counter(stem for s in surveys for stem in s["unknown_stems"])
    print(f"  unrecognised money lines: {sum(unknown.values())}")
    for text, count in unknown.most_common(30):
        print(f"    {count:5d}  {text}")
    print(f"  unrecognised lines without an amount: {sum(s['unknown_plain'] for s in surveys)}")
    for path in unreadable:
        print(f"  unreadable: {redact(path.name, strings)}")


if __name__ == "__main__":
    main()
