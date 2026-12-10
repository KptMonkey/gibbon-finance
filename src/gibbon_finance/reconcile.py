import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from gibbon_finance.core.errors import ChecksumError, ParseError
from gibbon_finance.core.event import Event, EventType
from gibbon_finance.core.statement import Statement
from gibbon_finance.inputs import load_statements
from gibbon_finance.ledger.adjustments import Adjustment, AdjustmentsError, read_adjustments
from gibbon_finance.ledger.fifo import LedgerAt, LedgerError, ledger_cache
from gibbon_finance.ledger.reconcile import GainCheck, PositionCheck, check_gains, check_statement
from gibbon_finance.store import StoreError, read_events

# Why a run compared too little to pass, as a code for the UI and the text the CLI prints.
NoEvidence = Literal["no_events", "no_statements", "no_positions_compared", "no_ing_figure"]
NO_EVIDENCE_TEXT: dict[NoEvidence, str] = {
    "no_events": "no events",
    "no_statements": "no statements",
    "no_positions_compared": "no statement positions compared",
    "no_ing_figure": "no sell has an ING figure",
}


@dataclass
class ReconcileReport:
    buys: int
    sells: int
    adjustments: int
    positions_open: int
    sells_exact: int
    sells_tolerance: int
    sells_mismatched: int
    sells_no_ing_figure: int
    sells_uncovered: int
    statements: int
    positions_matched: int
    positions_mismatched: int
    mismatched_gains: list[GainCheck]
    uncovered_lines: list[tuple[str, str, Decimal, str]]
    mismatched_positions: list[tuple[date, PositionCheck]]

    @property
    def no_evidence_code(self) -> NoEvidence | None:
        """Why the run compared too little to pass. None when it compared something."""
        if self.buys + self.sells == 0:
            return "no_events"
        if self.statements == 0:
            return "no_statements"
        if self.positions_matched + self.positions_mismatched == 0:
            return "no_positions_compared"
        if self.sells and self.sells_no_ing_figure == self.sells:
            return "no_ing_figure"
        return None

    @property
    def no_evidence_reason(self) -> str | None:
        """`no_evidence_code` in words."""
        code = self.no_evidence_code
        return None if code is None else NO_EVIDENCE_TEXT[code]

    @property
    def verdict(self) -> Literal["passed", "failed", "no_evidence"]:
        if self.sells_mismatched or self.sells_uncovered or self.positions_mismatched:
            return "failed"
        if self.no_evidence_reason is not None:
            return "no_evidence"
        return "passed"


def run(events_path: Path, adjustments_path: Path, statements_dir: Path) -> ReconcileReport:
    """Read the inputs and `reconcile` them."""
    events = read_events(events_path)
    adjustments = read_adjustments(adjustments_path)
    statements = load_statements(statements_dir)
    return reconcile(events, adjustments, statements, ledger_cache(events, adjustments))


def reconcile(
    events: list[Event],
    adjustments: list[Adjustment],
    statements: list[Statement],
    ledger_at: LedgerAt,
) -> ReconcileReport:
    """Build the ledger from events + adjustments and reconcile it against ING's figures."""
    ledger = ledger_at(None)
    gain_checks = check_gains(ledger)
    by_status = Counter(check.status for check in gain_checks)

    disposal_by_id = {disposal.event_id: disposal for disposal in ledger.disposals}
    uncovered_lines = []
    # Oldest first: an older opening lot changes what every later sell consumes.
    for item in sorted(ledger.uncovered, key=lambda item: disposal_by_id[item.event_id].date):
        disposal = disposal_by_id[item.event_id]
        # ING's gain implies the full cost of the sale; the part already consumed is subtracted.
        missing_cost = (
            str(disposal.proceeds - disposal.gain_ing - disposal.cost)
            if disposal.gain_ing is not None
            else "-"
        )
        uncovered_lines.append((item.event_id, item.isin, item.missing_qty, missing_cost))

    positions_matched = positions_mismatched = 0
    mismatched_positions: list[tuple[date, PositionCheck]] = []
    for statement in statements:
        for check in check_statement(ledger_at(statement.date), statement):
            if check.ok:
                positions_matched += 1
            else:
                positions_mismatched += 1
                mismatched_positions.append((statement.date, check))

    return ReconcileReport(
        buys=sum(1 for event in events if event.type == EventType.BUY),
        sells=sum(1 for event in events if event.type == EventType.SELL),
        adjustments=len(adjustments),
        positions_open=len(ledger.positions),
        sells_exact=by_status.get("exact", 0),
        sells_tolerance=by_status.get("tolerance", 0),
        sells_mismatched=by_status.get("mismatch", 0),
        sells_no_ing_figure=by_status.get("no_ing_figure", 0),
        sells_uncovered=len(ledger.uncovered),
        statements=len(statements),
        positions_matched=positions_matched,
        positions_mismatched=positions_mismatched,
        mismatched_gains=[check for check in gain_checks if check.status == "mismatch"],
        uncovered_lines=uncovered_lines,
        mismatched_positions=mismatched_positions,
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    verbose = "--verbose" in args
    positional = [arg for arg in args if arg != "--verbose"]
    if len(positional) != 3:
        usage = (
            "usage: python -m gibbon_finance.reconcile "
            "EVENTS ADJUSTMENTS STATEMENTS_DIR [--verbose]"
        )
        print(usage, file=sys.stderr)
        return 2

    try:
        report = run(Path(positional[0]), Path(positional[1]), Path(positional[2]))
    except (LedgerError, AdjustmentsError, StoreError, ParseError, ChecksumError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    print(f"events: {report.buys} buys, {report.sells} sells; adjustments: {report.adjustments}")
    print(f"positions: {report.positions_open} open")
    print(
        f"sells: {report.sells_exact} exact, {report.sells_tolerance} within tolerance, "
        f"{report.sells_mismatched} mismatched, {report.sells_no_ing_figure} without ING figure, "
        f"{report.sells_uncovered} uncovered"
    )
    print(
        f"statements: {report.statements}; positions: {report.positions_matched} matched, "
        f"{report.positions_mismatched} mismatched"
    )
    print(_verdict_line(report))

    if verbose:
        for check in report.mismatched_gains:
            diff = check.ours - check.ing if check.ing is not None else None
            ing_cost = check.ing_cost if check.ing_cost is not None else "-"
            print(
                f"  {check.event_id} {check.isin} {check.ours} {check.ing} {diff} "
                f"{check.qty} {ing_cost}"
            )
        for event_id, isin, missing_qty, missing_cost in report.uncovered_lines:
            print(f"  {event_id} {isin} {missing_qty} {missing_cost}")
        for statement_date, check in report.mismatched_positions:
            print(f"  {statement_date} {check.isin} {check.ours} {check.statement}")

    # 0 passed, 1 failed, 2 bad input (above), 3 nothing was compared.
    if report.verdict == "failed":
        return 1
    if report.verdict == "no_evidence":
        return 3
    return 0


def _verdict_line(report: ReconcileReport) -> str:
    if report.verdict == "failed":
        return "verdict: failed"
    if report.verdict == "no_evidence":
        return f"verdict: no evidence ({report.no_evidence_reason})"
    if report.sells_no_ing_figure:
        return f"verdict: passed ({report.sells_no_ing_figure} sells unverified)"
    return "verdict: passed"


if __name__ == "__main__":
    sys.exit(main())
