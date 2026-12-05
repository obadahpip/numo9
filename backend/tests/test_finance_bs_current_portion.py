"""FN-05-T08 — balance-sheet presentation hook: the current portion of long-term debt is
reclassified for display in K-02 (no posting).

Acceptance: the BS shows the current portion under current liabilities; the TB is unchanged. On the
FN-03 fixture at 31 Mar 2027 the car loan (a long-term liability account) shows "Current portion of
long-term debt — Vehicle loan — RBC Royal Bank" = the continuity's current portion under current
liabilities, its long-term row the rest, with the note; total liabilities, the balance-sheet
totals, the trial balance and the posted lines are the same with and without the hook; the tax
book and comparative columns are split per column; a date before the loan started shows nothing.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.finance.fixtures import load_fixture
from numo9.finance.reports.continuity import continuity
from numo9.finance.reports.presentation import current_portions
from numo9.ledger.models import JournalLine
from numo9.reports.engine import registry
from numo9.reports.statements import CURRENT_PORTION_HOOKS
from numo9.tenancy.context import org_context

pytestmark = pytest.mark.django_db
D = Decimal
AS_OF = dt.date(2027, 3, 31)


def _run(org: Any, **params: Any) -> dict[str, Any]:
    result = registry.get("balance_sheet").run(org, {"as_of": AS_OF.isoformat(), **params})
    return {row.key: row for row in [*result.rows, *result.totals]}


def test_current_portion_moves_to_current_liabilities_for_display() -> None:
    org = load_fixture()
    assert current_portions in CURRENT_PORTION_HOOKS
    roll = continuity(org, dt.date(2026, 11, 1), AS_OF).borrowed[0]
    code = roll.loan.loan_account.code
    with org_context(org):
        lines_before = JournalLine.objects.count()
    tb_before = registry.get("trial_balance").run(org, {"as_of": AS_OF.isoformat()}).as_dict()
    rows = _run(org)
    current = rows[f"current_portion:{code}"]
    assert current.label == "Current portion of long-term debt — Vehicle loan — RBC Royal Bank"
    assert current.values == [roll.current] and roll.current > 0
    assert rows[f"account:{code}"].values == [roll.long_term]
    assert "note:current_portion" in rows
    keys = list(rows)
    assert keys.index("group:current_liabilities") < keys.index(f"current_portion:{code}")
    assert keys.index(f"current_portion:{code}") < keys.index("total:current_liabilities")

    CURRENT_PORTION_HOOKS.remove(current_portions)
    try:
        plain = _run(org)
    finally:
        CURRENT_PORTION_HOOKS.append(current_portions)
    assert f"current_portion:{code}" not in plain and "note:current_portion" not in plain
    assert plain[f"account:{code}"].values == [roll.closing]
    for key in ("total:liabilities", "total:assets", "total:liabilities_and_equity"):
        assert rows[key].values == plain[key].values
    assert (
        rows["total:current_liabilities"].values[0] - plain["total:current_liabilities"].values[0]
        == roll.current
    )
    tb_after = registry.get("trial_balance").run(org, {"as_of": AS_OF.isoformat()}).as_dict()
    assert tb_after == tb_before
    with org_context(org):
        assert JournalLine.objects.count() == lines_before  # nothing posted


def test_comparative_columns_and_tax_book() -> None:
    org = load_fixture()
    code = continuity(org, dt.date(2026, 11, 1), AS_OF).borrowed[0].loan.loan_account.code
    rows = _run(org, compare="previous", periods=5, book="tax")
    current = rows[f"current_portion:{code}"].values
    long_term = rows[f"account:{code}"].values
    # 31 Mar, 28 Feb, 31 Jan, 31 Dec, 30 Nov 2026 (loan started 15 Nov), 31 Oct 2026 (none)
    assert all(v and v > 0 for v in current[:5]) and current[5] == D("0.00")
    assert long_term[5] == D("0.00")
    for i in range(5):
        closing = continuity(
            org, dt.date(2026, 11, 1), [AS_OF, dt.date(2027, 2, 28), dt.date(2027, 1, 31),
                                        dt.date(2026, 12, 31), dt.date(2026, 11, 30)][i], "tax"
        ).borrowed[0]  # fmt: skip
        assert current[i] == closing.current and long_term[i] == closing.long_term
