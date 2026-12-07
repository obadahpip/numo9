"""T-01-T38 — loader: bills and supplier credits after the conversion date via E-02 / E-03;
bills total = file; a repeated supplier invoice number is imported and listed, not blocked."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.ledger.models import JournalLine
from numo9.purchases.models import Bill, SupplierCredit
from numo9.tenancy.context import org_context
from tests.xero_dataset import Line, sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db
LOAD = ("chart_of_accounts", "contacts", "opening_balances", "open_payables", "bills")


def test_bills_credits_totals_and_duplicate_supplier_numbers() -> None:
    data = sample()
    supply = next(cid for cid, (name, _r) in data.contacts.items() if name.startswith("Trailhead"))
    # The same supplier invoice number twice (historic data): imported, reported.
    data.document(
        "bill",
        supply,
        "TS-2001",
        dt.date(2026, 7, 28),
        [Line("Freight", Decimal("1"), Decimal("75.00"), "5000")],
    )
    data.document(
        "supplier_credit",
        supply,
        "TS-CR-1",
        dt.date(2026, 7, 29),
        [Line("Damaged tent", Decimal("1"), Decimal("160.00"), "5000")],
    )
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    report = run_loaders(batch, *LOAD)["bills"]
    assert report.counts["reject"] == 0, report.rejects
    assert report.counts["create"] == 4
    expected = sum((d.sign * d.total for d in data.documents if not d.sales), Decimal(0))
    assert Decimal(report.totals["total"]) == expected  # bills total = file
    assert [d["number"] for d in report.totals["duplicates"]] == ["TS-2001"]
    with org_context(org):
        bills = Bill.objects.filter(is_opening=False)
        assert {b.supplier_invoice_no for b in bills} == {"TS-2001", "TS-2001 (2)", "RENT-07"}
        for bill in bills:
            assert bill.status == "awaiting_payment" and bill.journal_entry_id is not None
            lines = JournalLine.objects.filter(entry=bill.journal_entry)
            assert sum((x.debit for x in lines), Decimal(0)) == sum(
                (x.credit for x in lines), Decimal(0)
            )
        credit = SupplierCredit.objects.get()
        assert credit.supplier_reference == "TS-CR-1" and credit.total == Decimal("180.80")
    again = run_loaders(batch, "bills")["bills"]
    assert (again.counts["create"], again.counts["skip"]) == (0, 4)
