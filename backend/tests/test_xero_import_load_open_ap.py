"""T-01-T35 — loader: open AP at the conversion date by document (aged payables detail) as C-05
opening bills; AP aging = the Xero aged payables total; ties to the opening AP control."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.conversion.difference import difference
from numo9.conversion.services import current_session
from numo9.purchases.models import Bill
from numo9.reports.aging import age_side
from numo9.tenancy.context import org_context
from tests.xero_dataset import sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db
LOAD = ("chart_of_accounts", "contacts", "opening_balances", "open_payables")


def test_open_bills_tie_to_the_ap_control() -> None:
    files = [f for f in sample().files() if f[0] != "trial_balance" or "2026-06-30" in f[1]]
    org = import_org()
    batch = decided_batch(org, files)
    report = run_loaders(batch, *LOAD)["open_payables"]
    assert report.counts == {"create": 1, "update": 0, "skip": 0, "reject": 0}, report.rejects
    assert report.totals["outstanding"] == "565.00"
    with org_context(org):
        bill = Bill.objects.get(is_opening=True)
        assert bill.supplier_invoice_no == "TS-1001" and bill.number.startswith("OB-")
        assert bill.total == Decimal("565.00") and bill.journal_entry_id is None
        session = current_session(org)
        assert session is not None
        ap = next(c for c in difference(session).controls if c.role == "ap")
        assert ap.control == ap.documents == Decimal("565.00") and ap.matches
        aging = age_side(org, "payables", dt.date(2026, 6, 30))  # K-03 AP aging at the date
        total = sum((sum(r.amounts.values()) for r in aging.rows.values()), Decimal("0"))
        assert total == Decimal("565.00")  # = the Xero aged payables total
    again = run_loaders(batch, "open_payables")["open_payables"]
    assert (again.counts["create"], again.counts["update"], again.counts["skip"]) == (0, 0, 1)
