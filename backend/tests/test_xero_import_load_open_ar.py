"""T-01-T34 — loader: open AR at the conversion date by document (aged receivables detail) as
C-05 opening invoices with the outstanding amount; ties to the opening AR control; AR aging at
the conversion date = the Xero aged receivables total."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.conversion.difference import difference
from numo9.conversion.services import current_session
from numo9.reports.aging import age_side
from numo9.sales.current import ar_aging
from numo9.sales.models import Invoice
from numo9.tenancy.context import org_context
from tests.xero_dataset import sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db
LOAD = ("chart_of_accounts", "contacts", "opening_balances", "open_receivables")


def opening_files() -> list[tuple[str, str, bytes]]:
    return [f for f in sample().files() if f[0] != "trial_balance" or "2026-06-30" in f[1]]


def test_open_invoices_tie_to_the_control_and_the_aged_total() -> None:
    org = import_org()
    batch = decided_batch(org, opening_files())
    report = run_loaders(batch, *LOAD)["open_receivables"]
    assert report.counts == {"create": 2, "update": 0, "skip": 0, "reject": 0}, report.rejects
    assert report.totals["outstanding"] == "2390.00"
    with org_context(org):
        invoices = {i.number: i for i in Invoice.objects.filter(is_opening=True)}
        assert set(invoices) == {"INV-0090", "INV-0095"}  # Xero's numbers kept
        # Not in the sales export (raised before it): its total is what was still owed.
        assert invoices["INV-0095"].total == Decimal("1260.00")
        assert all(i.journal_entry_id is None for i in invoices.values())  # posts nothing
        session = current_session(org)
        assert session is not None
        ar = next(c for c in difference(session).controls if c.role == "ar")
        assert ar.documents == ar.control == Decimal("2390.00")  # ties to the AR control
        assert ar.matches and ar.count == 2
        aging = ar_aging(org, dt.date(2026, 6, 30))  # AR aging at the conversion date
        assert sum((sum(b.values()) for b in aging.values()), Decimal("0")) == Decimal("2390.00")
        k03 = age_side(org, "receivables", dt.date(2026, 6, 30))  # K-03 aged receivables
        assert sum((sum(r.amounts.values()) for r in k03.rows.values()), Decimal("0")) == Decimal(
            "2390.00"
        )
    again = run_loaders(batch, "open_receivables")["open_receivables"]
    assert (again.counts["create"], again.counts["update"]) == (0, 0)


def test_wrong_date_and_credits_are_rejected() -> None:
    org = import_org()
    batch = decided_batch(org, opening_files(), conversion_date=dt.date(2026, 7, 2))
    report = run_loaders(batch, *LOAD)["open_receivables"]
    assert report.counts["reject"] >= 1
    assert "2026-07-01" in report.rejects[0]["reason"]  # the date the report must be at


def test_open_credit_is_rejected_with_the_reason() -> None:
    from numo9.xero_import.models import ImportRow

    org = import_org()
    batch = decided_batch(org, opening_files())
    with org_context(org):
        row = ImportRow.objects.filter(batch=batch, file__export_type="aged_receivables").first()
        assert row is not None
        row.parsed = {**row.parsed, "transaction": "Credit Note CN-0007", "total": "-50.00"}
        row.save(update_fields=["parsed"])
    report = run_loaders(batch, *LOAD)["open_receivables"]
    assert (
        report.counts["reject"] == 1 and "correcting opening journal" in report.rejects[0]["reason"]
    )


def test_total_from_the_sales_export_when_the_document_is_in_it() -> None:
    from numo9.xero_import.models import ImportRow

    org = import_org()
    batch = decided_batch(org, opening_files())
    with org_context(org):
        row = ImportRow.objects.filter(batch=batch, file__export_type="sales_invoices").first()
        assert row is not None
        row.parsed = {**row.parsed, "number": "INV-0095", "total": "2260.00"}
        row.save(update_fields=["parsed"])
    run_loaders(batch, *LOAD)
    with org_context(org):
        invoice = Invoice.objects.get(number="INV-0095")
        assert (invoice.total, invoice.amount_paid) == (Decimal("2260.00"), Decimal("1000.00"))
        assert invoice.status == "partially_paid"
