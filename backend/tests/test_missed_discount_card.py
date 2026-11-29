"""E-07-T11 — the purchases overview's missed-discount card: the last 90 days' missed early-payment
discounts, the same figure as the report endpoint for those dates; captured shown beside it; the
largest misses link to their bills."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.contacts.models import PaymentTerm
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.payment_helpers import fund, payment_books

pytestmark = pytest.mark.django_db
D = Decimal


def test_card_total_equals_the_report() -> None:
    books: dict[str, Any] = payment_books()
    fund(books, "50000.00")
    today = timezone.localdate()
    with org_context(books["org"]):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    month_ago = today - dt.timedelta(days=30)
    for number, price in (("M-1", "1000.00"), ("M-2", "250.00")):  # unpaid: 20.00 + 5.00 missed
        approve(
            bill(books, [("1", price)], supplier_invoice_no=number, terms=term, date=month_ago),
            books["owner"],
        )
    early = approve(
        bill(books, [("1", "500.00")], supplier_invoice_no="M-3", terms=term, date=today),
        books["owner"],
    )
    bill_payments.pay_bill(early, books["bank"], today, D("490.00"), books["owner"])
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}"
    card = client.get(f"{base}/bills/overview", {"section": "discounts"}).json()["discounts"]
    assert (card["missed"], card["missed_count"], card["captured"]) == ("25.00", 2, "10.00")
    assert [row["missed"] for row in card["largest"]] == ["20.00", "5.00"]
    assert card["largest"][0]["url"].startswith(f"/o/{books['org'].public_id}/purchases/bills/")
    report = client.get(
        f"{base}/documents/purchases/early-payment-discounts",
        {"date_from": card["date_from"], "date_to": card["date_to"]},
    ).json()
    assert report["missed"] == card["missed"] and report["captured"] == card["captured"]
