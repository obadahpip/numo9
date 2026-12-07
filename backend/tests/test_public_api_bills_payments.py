"""W-01-T16 — bills, payments and credit notes through the public API: a payment recorded and
allocated through the API reduces accounts receivable — and the invoice's amount due — by
**exactly** the amount allocated (Dr bank / Cr AR posted by D-05); auto-allocation, later
allocation, overpayment kept as credit; bills created and approved; credit notes read."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum
from django.test import Client

from numo9.banking.services import create_bank_account
from numo9.ledger.models import Account, JournalLine
from numo9.sales.models import Invoice
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db

API = "/api/public/v1"


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    bank = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    _key, plain = issue_key(
        books["org"], ["accounting:read", "accounting:write"], created_by=who["owner"]
    )
    first = approve(draft(books, [("10", "100.00", "sales.ON.standard")]), who["owner"])
    second = approve(draft(books, [("2", "100.00", "sales.ON.standard")]), who["owner"])
    return {**books, **who, "bank": bank, "plain": plain, "first": first, "second": second}


def call(ctx: dict[str, Any], verb: str, path: str, body: Any = None) -> Any:
    kwargs: dict[str, Any] = {"headers": bearer(ctx["plain"])}
    if body is not None:
        kwargs.update(data=body, content_type="application/json")
    return getattr(Client(), verb)(f"{API}{path}", **kwargs)


def ar_balance(org: Any) -> Decimal:
    with org_context(org):
        ar = Account.objects.get(system_role="ar")
        sums = JournalLine.objects.filter(account=ar, entry__status="posted").aggregate(
            d=Sum("debit"), c=Sum("credit")
        )
    return (sums["d"] or Decimal(0)) - (sums["c"] or Decimal(0))


def amount_due(org: Any, invoice: Invoice) -> Decimal:
    with org_context(org):
        fresh = Invoice.objects.get(pk=invoice.pk)
    return Decimal(fresh.total) - Decimal(fresh.amount_paid)


def test_payment_via_api_reduces_ar_exactly(ctx: dict[str, Any]) -> None:
    org, invoice = ctx["org"], ctx["first"]
    before = ar_balance(org)
    assert amount_due(org, invoice) == Decimal("1130.00")
    response = call(
        ctx,
        "post",
        "/payments",
        {
            "customer": str(ctx["customers"]["ON"].public_id),
            "bank_account": str(ctx["bank"].public_id),
            "date": "2026-06-20",
            "amount": "500.00",
            "reference": "EFT 4471",
            "allocations": [{"invoice": str(invoice.public_id), "amount": "500.00"}],
        },
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert (body["amount"], body["allocated"], body["credit"]) == ("500.00", "500.00", "0.00")
    assert body["allocations"][0]["invoice_id"] == str(invoice.public_id)
    assert ar_balance(org) == before - Decimal("500.00")  # exactly the payment
    assert amount_due(org, invoice) == Decimal("630.00")
    seen = call(ctx, "get", f"/invoices/{invoice.public_id}").json()
    assert seen["amount_due"] == "630.00" and seen["status"] == "partially_paid"
    assert call(ctx, "get", f"/payments/{body['id']}").json()["id"] == body["id"]


def test_auto_allocation_unallocate_reallocate_and_credit(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    before = ar_balance(org)
    customer, bank = str(ctx["customers"]["ON"].public_id), str(ctx["bank"].public_id)
    credit_only = call(
        ctx,
        "post",
        "/payments",
        {
            "customer": customer,
            "bank_account": bank,
            "date": "2026-06-20",
            "amount": "100.00",
            "allocations": [],
        },
    ).json()
    assert credit_only["allocated"] == "0.00" and credit_only["credit"] == "100.00"
    paid = call(
        ctx,
        "post",
        "/payments",
        {
            "customer": customer,
            "bank_account": bank,
            "date": "2026-06-20",
            "amount": "226.00",
            "allocations": [{"invoice": str(ctx["first"].public_id), "amount": "226.00"}],
        },
    ).json()
    over = call(
        ctx,
        "post",
        f"/payments/{paid['id']}/allocate",
        {"allocations": [{"invoice": str(ctx["second"].public_id), "amount": "1.00"}]},
    )
    assert over.status_code == 400 and over.json()["code"] == "sales.allocation.over_source"
    # Move it: unallocate from the first invoice, allocate to the second.
    removed = call(
        ctx,
        "post",
        f"/payments/{paid['id']}/unallocate",
        {"allocation": paid["allocations"][0]["id"], "reason": "Wrong invoice"},
    )
    assert removed.status_code == 200, removed.content
    assert removed.json()["unallocated"] == "226.00"
    moved = call(
        ctx,
        "post",
        f"/payments/{paid['id']}/allocate",
        {"allocations": [{"invoice": str(ctx["second"].public_id), "amount": "226.00"}]},
    )
    assert moved.status_code == 200, moved.content
    assert amount_due(org, ctx["second"]) == Decimal("0.00")
    assert amount_due(org, ctx["first"]) == Decimal("1130.00")
    auto = call(
        ctx,
        "post",
        "/payments",
        {
            "customer": customer,
            "bank_account": bank,
            "date": "2026-06-21",
            "amount": "1200.00",
        },
    ).json()
    assert auto["allocated"] == "1130.00" and auto["credit"] == "70.00"  # overpayment kept
    assert ar_balance(org) == before - Decimal("100.00") - Decimal("226.00") - Decimal("1200.00")
    listed = call(ctx, "get", f"/payments?contact_id={customer}").json()
    assert len(listed["data"]) == 3
    refused = call(
        ctx,
        "post",
        "/payments",
        {
            "customer": customer,
            "bank_account": bank,
            "date": "2026-06-21",
            "amount": "0",
        },
    )
    assert refused.status_code == 400


def test_bills_create_approve_and_credit_notes_read() -> None:
    from tests.bill_helpers import bill_books

    books = bill_books()
    _key, plain = issue_key(
        books["org"], ["accounting:read", "accounting:write"], created_by=books["owner"]
    )
    headers = bearer(plain)
    body = {
        "supplier": str(books["supplier"].public_id),
        "date": "2026-06-15",
        "supplier_invoice_no": "INV-9981",
        "tax_mode": "no_tax",
        "lines": [
            {
                "description": "Paper",
                "quantity": "2",
                "unit_price": "40.00",
                "account": str(books["expense"].public_id),
            }
        ],
    }
    created = Client().post(f"{API}/bills", body, content_type="application/json", headers=headers)
    assert created.status_code == 201, created.content
    bill = created.json()
    assert bill["status"] == "draft" and bill["total"] == "80.00"
    approved = Client().post(f"{API}/bills/{bill['id']}/approve", headers=headers)
    assert approved.status_code == 200, approved.content
    assert approved.json()["status"] == "awaiting_payment" and approved.json()["number"]
    duplicate = Client().post(
        f"{API}/bills", body, content_type="application/json", headers=headers
    )
    assert duplicate.status_code == 400
    listed = Client().get(f"{API}/bills?status=awaiting_payment", headers=headers).json()
    assert [b["id"] for b in listed["data"]] == [bill["id"]]
    notes = Client().get(f"{API}/credit-notes", headers=headers)
    assert notes.status_code == 200 and notes.json()["data"] == []
