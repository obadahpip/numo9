"""T-01-T37 — loader: payments and allocations on invoices / credit notes (partial,
over-payment → credit, prepayment) via D-05; AR per contact = Xero's at each month-end."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal

import pytest

from numo9.contacts.models import Contact
from numo9.reports.aging import age_side
from numo9.sales.models import CreditNote, CustomerCredit, CustomerPayment, Invoice
from numo9.tenancy.context import org_context
from tests.xero_dataset import Dataset, Line, sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db
LOAD = (
    "chart_of_accounts",
    "contacts",
    "opening_balances",
    "open_receivables",
    "sales_invoices",
    "receivable_payments",
)


def expected_ar(data: Dataset, day: dt.date) -> dict[str, Decimal]:
    """Xero's receivables per contact name at ``day`` (documents − payments)."""
    owed: dict[str, Decimal] = defaultdict(Decimal)
    for cid, _n, _d, _t, left in data.open_ar:
        owed[data.contacts[cid][0]] += left
    for doc in data.documents:
        if doc.sales and doc.date <= day:
            owed[data.contacts[doc.contact][0]] += doc.sign * doc.total
    for move in data.movements:
        if move.source == "Receivable Payment" and move.date <= day:
            owed[data.contacts[move.contact][0]] += sum(a for c, a in move.lines if c == "610")
    return {k: v for k, v in owed.items() if v}


def numo9_ar(org: object, day: dt.date) -> dict[str, Decimal]:
    aging = age_side(org, "receivables", day)
    names = {c.pk: c.display_name for c in Contact.objects.all()}
    found = {names[pk]: sum(row.amounts.values(), Decimal(0)) for pk, row in aging.rows.items()}
    return {k: v for k, v in found.items() if v}


def test_partial_full_payments_and_ar_per_contact_each_month_end() -> None:
    data = sample()
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    reports = run_loaders(batch, *LOAD)
    report = reports["receivable_payments"]
    assert report.counts["reject"] == 0, report.rejects
    assert report.counts["create"] == 2 and report.totals["total"] == "1907.98"
    with org_context(org):
        assert Invoice.objects.get(number="INV-0101").status == "paid"
        partly = Invoice.objects.get(number="INV-0102")
        assert partly.status == "partially_paid" and partly.amount_paid == Decimal("500.00")
        for day in data.month_ends():
            assert numo9_ar(org, day) == expected_ar(data, day), day
    again = run_loaders(batch, "receivable_payments")["receivable_payments"]
    assert (again.counts["create"], again.counts["skip"]) == (0, 2)


def test_overpayment_prepayment_and_allocated_credit_note() -> None:
    data = Dataset()
    lake = data.contact("Lakeshore Paddle Club")
    early = data.contact("Early Bird Outfitters")
    data.balance("1010", "1000.00")
    data.close_opening()
    invoice = data.document(
        "invoice",
        lake,
        "INV-0201",
        dt.date(2026, 7, 3),
        [Line("Tent", Decimal("1"), Decimal("100.00"), "4000")],
    )
    note = data.document(
        "credit_note",
        lake,
        "CN-0201",
        dt.date(2026, 7, 4),
        [Line("Discount", Decimal("1"), Decimal("10.00"), "4000")],
    )
    note.paid = note.total  # allocated in Xero: shown as PAID
    data.pay(invoice, dt.date(2026, 7, 10), "120.00")  # 113.00 owed: 7.00 overpaid
    data.movements.append(
        type(data.movements[0])(
            dt.date(2026, 7, 12),
            "Receivable Prepayment",
            "Deposit",
            "DEP-1",
            early,
            [("1010", Decimal("50.00")), ("610", Decimal("-50.00"))],
        )
    )
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    report = run_loaders(batch, *LOAD)["receivable_payments"]
    assert report.counts["reject"] == 0, report.rejects
    with org_context(org):
        assert Invoice.objects.get(number="INV-0201").status == "paid"
        credits = {c.contact.display_name: c.amount for c in CustomerCredit.objects.all()}
        assert credits["Early Bird Outfitters"] == Decimal("50.00")  # a prepayment
        # The credit note (allocated in Xero on 4 Jul) is applied first: 113.00 − 11.30 owed,
        # then 120.00 received on 10 Jul — 18.30 over: the customer's credit (an overpayment).
        lake_credit = sum(
            (
                c.amount
                for c in CustomerCredit.objects.filter(
                    contact__display_name="Lakeshore Paddle Club"
                )
            ),
            Decimal(0),
        )
        assert lake_credit == Decimal("18.30")
        assert CustomerPayment.objects.count() == 2
        assert CreditNote.objects.get(number="CN-0201").status == "applied"
