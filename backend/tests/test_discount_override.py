"""E-07-T06 — manual override of the early-payment discount (apply / skip) with a reason, audited:
apply takes the discount after the window, skip takes none inside it; no reason, no override; a
posted payment can't be overridden; the batch API carries an override per bill."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.contacts.models import PaymentTerm
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.purchases.models import Bill, BillPayment, DiscountSource
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.payment_helpers import DAY, fund, payment_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    with org_context(books["org"]):
        books["term"] = PaymentTerm.objects.get(code="2_10_net_30")
    return books


def discounted_bill(books: dict[str, Any], number: str) -> Bill:
    """100.00 on 2/10 net 30 (no tax): 2.00 off inside the window."""
    made: Bill = approve(
        bill(books, [("1", "100.00")], supplier_invoice_no=number, terms=books["term"]),
        books["owner"],
    )
    return made


def test_apply_after_the_window_with_reason(books: dict[str, Any]) -> None:
    late = DAY + dt.timedelta(days=20)
    row = bill_payments.record_payment(discounted_bill(books, "O-1"), books["bank"], late, D("98"))
    with pytest.raises(bill_payments.PaymentRefused) as refused:
        bill_payments.override_discount(row, "apply", books["owner"], reason=" ")
    assert refused.value.code == "purchases.discount.reason_required"
    bill_payments.override_discount(
        row, "apply", books["owner"], reason="Supplier agreed by phone, ref. 4411"
    )
    posted = bill_payments.post_payment(row, books["owner"])
    assert (posted.discount, posted.discount_source) == (D("2.00"), DiscountSource.APPLIED)
    with org_context(books["org"]):
        event = AuditEvent.objects.get(action="purchases.bill_payment.discount_overridden")
    assert event.changes["discount"] == ["0.00", "2.00"]
    assert event.meta["reason"] == "Supplier agreed by phone, ref. 4411"
    with pytest.raises(bill_payments.PaymentRefused) as posted_refused:
        bill_payments.override_discount(row, "skip", books["owner"], reason="Changed my mind")
    assert posted_refused.value.code == "purchases.discount.posted"


def test_skip_inside_the_window(books: dict[str, Any]) -> None:
    row = bill_payments.record_payment(
        discounted_bill(books, "O-2"), books["bank"], DAY, D("100.00")
    )
    bill_payments.override_discount(row, "skip", books["owner"], reason="Paying in full as agreed")
    posted = bill_payments.post_payment(row, books["owner"])
    assert (posted.discount, posted.discount_source) == (D("0.00"), DiscountSource.SKIPPED)
    assert posted.discount_reason == "Paying in full as agreed"


def test_batch_api_override(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    target = discounted_bill(books, "O-3")
    body = {
        "bank_account": str(books["bank"].public_id),
        "method": "bank",
        "payment_date": (DAY + dt.timedelta(days=30)).isoformat(),
        "payments": [
            {
                "bill": str(target.public_id),
                "amount": "98.00",
                "discount_override": "apply",
                "discount_reason": "Early-pay agreement",
            }
        ],
    }
    made = client.post(
        f"/api/v1/o/{books['org'].public_id}/payment-batches", body, content_type="application/json"
    )
    assert made.status_code == 201, made.content
    (row,) = made.json()["payments"]
    assert (row["discount"], row["discount_source"]) == ("2.00", "applied")
    with org_context(books["org"]):
        assert BillPayment.objects.get(public_id=row["id"]).discount_reason == "Early-pay agreement"
