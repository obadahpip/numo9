"""T-01-T39 — loader: bill payments and allocations; AP per contact = Xero's aged payables at
each month-end; a supplier credit Xero allocated is applied; money beyond the open bills is
refused with the amount."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal

import pytest

from numo9.contacts.models import Contact
from numo9.purchases.models import Bill, BillPayment, SupplierCredit
from numo9.reports.aging import age_side
from numo9.tenancy.context import org_context
from tests.xero_dataset import Dataset, Line, sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db
LOAD = (
    "chart_of_accounts",
    "contacts",
    "opening_balances",
    "open_receivables",
    "open_payables",
    "opening_post",
    "bills",
    "payable_payments",
)


def expected_ap(data: Dataset, day: dt.date) -> dict[str, Decimal]:
    owed: dict[str, Decimal] = defaultdict(Decimal)
    for cid, _n, _d, _t, left in data.open_ap:
        owed[data.contacts[cid][0]] += left
    for doc in data.documents:
        if not doc.sales and doc.date <= day:
            owed[data.contacts[doc.contact][0]] += doc.sign * doc.total
    for move in data.movements:
        if move.source == "Payable Payment" and move.date <= day:
            owed[data.contacts[move.contact][0]] -= sum(a for c, a in move.lines if c == "800")
    return {k: v for k, v in owed.items() if v}


def numo9_ap(org: object, day: dt.date) -> dict[str, Decimal]:
    aging = age_side(org, "payables", day)
    names = {c.pk: c.display_name for c in Contact.objects.all()}
    found = {names[pk]: sum(row.amounts.values(), Decimal(0)) for pk, row in aging.rows.items()}
    return {k: v for k, v in found.items() if v}


def test_bill_payments_and_ap_per_contact_each_month_end() -> None:
    data = sample()
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    reports = run_loaders(batch, *LOAD)
    assert reports["opening_post"].counts["create"] == 1, reports["opening_post"].rejects
    report = reports["payable_payments"]
    assert report.counts["reject"] == 0, report.rejects
    assert report.counts["create"] == 1
    with org_context(org):
        assert Bill.objects.get(supplier_invoice_no="TS-2001").status == "paid"
        for day in data.month_ends():
            assert numo9_ap(org, day) == expected_ap(data, day), day
    again = run_loaders(batch, "payable_payments")["payable_payments"]
    assert (again.counts["create"], again.counts["skip"]) == (0, 1)


def test_partial_payment_allocated_credit_and_overpayment_refused() -> None:
    data = Dataset()
    supply = data.contact("Trailhead Supply Wholesale", "supplier")
    data.balance("1010", "5000.00")
    data.close_opening()
    bill = data.document(
        "bill",
        supply,
        "TS-3001",
        dt.date(2026, 7, 2),
        [Line("Stock", Decimal("1"), Decimal("1000.00"), "5000")],
    )
    credit = data.document(
        "supplier_credit",
        supply,
        "TS-CR-9",
        dt.date(2026, 7, 3),
        [Line("Return", Decimal("1"), Decimal("100.00"), "5000")],
    )
    credit.paid = credit.total  # allocated in Xero
    data.pay(bill, dt.date(2026, 7, 9), "400.00")  # partial
    data.pay(bill, dt.date(2026, 7, 20), "900.00")  # 1130 − 113 − 400 = 617 owed: 283 too much
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    report = run_loaders(batch, *LOAD)["payable_payments"]
    assert report.counts["create"] == 1 and report.counts["reject"] == 1
    assert "283.00" in report.rejects[0]["reason"]
    with org_context(org):
        made = Bill.objects.get(supplier_invoice_no="TS-3001")
        assert made.status == "partially_paid"
        assert SupplierCredit.objects.get().status == "applied"
        assert BillPayment.objects.count() == 1
