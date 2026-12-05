"""K-10-T09 — gap-57 on the teardown books (docs/xero_teardown.md: REFINED, Petty Cash credited
417.22 on 3 Jun and 576.95 on 15 Jun 2026): the trial balance is sorted by account code with
opening / movement / closing, then the proposed-adjustment columns and the adjusted balance
(Xero's trial balance has neither the period columns nor adjustments). The screen side is
frontend/e2e/gap-57.spec.ts.

- sorted by code (assets first, not expenses), opening / debits / credits / closing for a period
  starting 10 Jun: Petty Cash opening Cr 417.22, credits 576.95, closing Cr 994.17;
- AJE-1 reclasses the overdraft to the shareholder loan; adjusted Petty Cash 0.00, Shareholder
  Loan Cr 994.17; adjusted = TB + adjustments on every line and the adjusted columns balance;
- posting AJE-1 moves it into the movement columns and out of the adjustment columns, and the
  adjusted balances don't change; the export carries the same rows.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.adjustments.adjusted_tb import adjusted_trial_balance
from numo9.adjustments.posting import POSTED, post_selected
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from tests.adjustment_helpers import make_adjustment
from tests.assurance_helpers import refined

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 6, 10), dt.date(2026, 12, 31)


@pytest.fixture
def books() -> dict[str, Any]:
    return refined(registration=False, conversion=False)


@pytest.mark.gap("gap-57")
def test_sorted_tb_opening_movement_closing_and_adjusted_columns(books: dict[str, Any]) -> None:
    org, acc = books["org"], books["accounts"]
    with org_context(org):
        aje = make_adjustment(
            org,
            [(acc["1000"], "994.17", ""), (acc["2900"], "", "994.17")],
            journal_type="reclass",
            description="Reclass petty cash overdraft to the shareholder loan",
        )
        result = adjusted_trial_balance("accounting", START, END)
        codes = [row.code for row in result.rows]
        assert codes == sorted(codes) and codes[0] == "1000"  # assets first
        assert codes == ["1000", "2900", "5515", "5590", "5920"]
        rows = {row.code: row for row in result.rows}
        petty = rows["1000"]
        # opening Cr 417.22 · debits – · credits 576.95 · closing Cr 994.17
        assert petty.values()[:6] == [D("0"), D("417.22"), D("0"), D("576.95"), D("0"), D("994.17")]
        # adjustment Dr 994.17 → adjusted 0.00
        assert petty.values()[6:] == [D("994.17"), D("0"), D("0"), D("0")]
        assert [ref.label for ref in petty.adjustments] == ["AJE-1"]
        assert rows["2900"].values()[6:] == [D("0"), D("994.17"), D("0"), D("994.17")]
        for row in result.rows:
            assert row.adjusted == row.closing + row.adjustment_debit - row.adjustment_credit
        totals = result.column_totals()
        assert totals[8] == totals[9] == D("994.17") and result.balanced
        before = {row.code: row.adjusted for row in result.rows}

        [outcome] = post_selected([aje], user=None)
        assert outcome.outcome == POSTED, outcome.problems
        after = adjusted_trial_balance("accounting", START, END)
        rows = {row.code: row for row in after.rows}
        assert (rows["1000"].debit, rows["1000"].closing, rows["1000"].adjustment_debit) == (
            D("994.17"),
            D("0.00"),
            D("0"),
        )
        assert after.adjustments == ()
        assert {row.code: row.adjusted for row in after.rows} == before

        export = registry.get("adjusted_trial_balance").run(
            org, {"date_from": START, "date_to": END, "book": "accounting"}
        )
        assert [r.key for r in export.rows] == [f"account:{row.code}" for row in after.rows]
        assert export.totals[0].values == after.column_totals()
