"""Side-by-side tax statements (K-08-T08): Accounting · Adjustments · Tax, with a per-line
reconciliation assertion.

``side_by_side(accounting_rows, tax_rows)`` merges one run per book line by line (the engine's
``merge_side_by_side``, K-07-T14: the accounting run's order, a line only in the tax run after its
predecessor there; values accounting, tax − accounting, tax; each figure drills into its own book,
an adjustment has none). A computed line keeps the tax run's label ("Income tax — draft
estimate").

``assert_reconciled(rows, expected)`` is the assertion: on every line accounting + adjustments =
tax, and where an independent figure says what a line's adjustment must be (``expected``: row key
→ amount — the Schedule 1 categories on an income-statement account, the Schedule 1 total on net
income for tax, the G-08 income tax on the income-tax line, the one-book lines on a balance-sheet
account), the adjustment equals it. Every failure is one ``tax_statements.unreconciled`` error
alert naming the line (the red banner and a ``reports.integrity_failed`` event).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.reports.engine import ReportRow, log, merge_side_by_side

ZERO = Decimal("0.00")


def side_by_side(accounting: Sequence[ReportRow], tax: Sequence[ReportRow]) -> list[ReportRow]:
    """The merged rows (module docstring)."""
    merged = merge_side_by_side(accounting, tax)
    tax_labels = {row.key: row.label for row in tax if not row.key.startswith("account:")}
    return [
        dataclasses.replace(row, label=tax_labels[row.key]) if row.key in tax_labels else row
        for row in merged
    ]


def _problem(row: ReportRow, detail: str, found: Decimal, wanted: Decimal) -> dict[str, Any]:
    return {
        "code": "tax_statements.unreconciled",
        "level": "error",
        "message": _("%(line)s doesn't reconcile: %(detail)s %(found)s, expected %(wanted)s.")
        % {"line": row.label, "detail": detail, "found": f"{found:.2f}", "wanted": f"{wanted:.2f}"},
        "detail": {"row": row.key, "found": f"{found:.2f}", "expected": f"{wanted:.2f}"},
    }


def assert_reconciled(
    rows: Sequence[ReportRow], expected: dict[str, Decimal], organisation: Any = None
) -> list[dict[str, Any]]:
    """The per-line reconciliation assertion (module docstring); [] when every line holds."""
    problems: list[dict[str, Any]] = []
    for row in rows:
        if row.kind in ("section", "text") or len(row.values) != 3:
            continue
        accounting, adjustment, tax = (v or ZERO for v in row.values)
        if accounting + adjustment != tax:
            problems.append(
                _problem(row, str(_("accounting + adjustments =")), accounting + adjustment, tax)
            )
            continue
        wanted = expected.get(row.key)
        if wanted is not None and adjustment != wanted:
            problems.append(_problem(row, str(_("adjustment")), adjustment, wanted))
    for problem in problems:
        log.error(
            "reports.integrity_failed",
            report="tax_statements",
            organisation=str(getattr(organisation, "public_id", "")),
            code=problem["code"],
            detail=problem["detail"],
        )
    return problems


__all__ = ["assert_reconciled", "side_by_side"]
