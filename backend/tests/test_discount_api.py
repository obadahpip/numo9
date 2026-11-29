"""E-07-T08 — the early-payment discount on the documents' API (``discount_available``,
``discount_until``, ``discount_days_left``, ``discount_pay``) for a bill and an invoice inside
their window, none once paid or without terms; the captured/missed report endpoints per side;
the OpenAPI schema."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from numo9.banking.services import create_bank_account
from numo9.contacts.models import PaymentTerm
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.sales.posting import approve as approve_invoice
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.journal_helpers import people
from tests.payment_helpers import fund, payment_books
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal


def term(org: Any) -> PaymentTerm:
    with org_context(org):
        found: PaymentTerm = PaymentTerm.objects.get(code="2_10_net_30")
        return found


def client_of(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def test_bill_fields_and_purchase_report() -> None:
    books = payment_books()
    fund(books)
    today = timezone.localdate()
    on_terms = approve(
        bill(
            books,
            [("1", "500.00")],
            supplier_invoice_no="A-1",
            terms=term(books["org"]),
            date=today,
        ),
        books["owner"],
    )
    plain = approve(bill(books, [("1", "50.00")], supplier_invoice_no="A-2"), books["owner"])
    client = client_of(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}"
    shown = client.get(f"{base}/bills/{on_terms.public_id}").json()
    assert {k: shown[k] for k in shown if k.startswith("discount_") and k != "discount_type"} == {
        "discount_available": "10.00",
        "discount_until": (today + dt.timedelta(days=10)).isoformat(),
        "discount_days_left": 10,
        "discount_pay": "490.00",
        "discount_value": shown["discount_value"],
        "discount_total": shown["discount_total"],
    }
    assert client.get(f"{base}/bills/{plain.public_id}").json()["discount_available"] is None
    bill_payments.pay_bill(on_terms, books["bank"], today, D("490.00"), books["owner"])
    paid = client.get(f"{base}/bills/{on_terms.public_id}").json()
    assert paid["discount_available"] is None and paid["status"] == "paid"
    report = client.get(
        f"{base}/documents/purchases/early-payment-discounts",
        {"date_from": today.replace(day=1).isoformat(), "date_to": today.isoformat()},
    ).json()
    assert report["captured"] == "10.00" and report["captured_rows"][0]["taken"] == "10.00"
    bad = client.get(f"{base}/documents/purchases/early-payment-discounts", {"date_from": "June"})
    assert bad.status_code == 400


def test_invoice_fields_sales_report_and_schema() -> None:
    books = sales_books()
    books.update(people(books["org"]))
    create_bank_account(books["org"], type="chequing", display_name="TD")
    today = timezone.localdate()
    invoice = approve_invoice(
        draft(books, [("1", "1000.00", "sales.ON.standard")], terms=term(books["org"]), date=today),
        books["owner"],
    )
    client = client_of(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}"
    shown = client.get(f"{base}/invoices/{invoice.public_id}").json()
    assert (shown["discount_available"], shown["discount_pay"]) == ("22.60", "1107.40")
    report = client.get(f"{base}/documents/sales/early-payment-discounts").json()
    assert (report["side"], report["captured"], report["missed"]) == ("sales", "0.00", "0.00")
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in ("purchases", "sales"):
        assert f"/api/v1/o/{{org}}/documents/{path}/early-payment-discounts" in schema.getvalue()


def test_open_invoices_carry_the_discount_and_its_suggestion() -> None:
    """E-07-T10: the payments screen's open invoices say the discount and the days left, and
    the suggested allocation for a discounted payment is the discounted balance."""
    books = sales_books()
    books.update(people(books["org"]))
    today = timezone.localdate()
    invoice = approve_invoice(
        draft(books, [("1", "1000.00", "sales.ON.standard")], terms=term(books["org"]), date=today),
        books["owner"],
    )
    client = client_of(books["owner"])
    rows = client.get(
        f"/api/v1/o/{books['org'].public_id}/payments-received/open-invoices",
        {"customer": str(books["customers"]["ON"].public_id), "amount": "1107.40"},
    ).json()["results"]
    row = next(r for r in rows if r["id"] == str(invoice.public_id))
    assert (row["discount_available"], row["discount_days_left"]) == ("22.60", 10)
    assert row["suggested"] == "1107.40"
