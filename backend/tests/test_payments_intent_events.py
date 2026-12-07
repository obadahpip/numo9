"""P-02-T07 — ``payment_intent.succeeded / processing / payment_failed`` → status, D-05 payment
allocated to the current revision, JE to Stripe Clearing; exactly once. Acceptance: a replay ×3 →
one payment.

Covers: after the revision to 101-1 the payer pays 1,017.00; the succeeded event — delivered three
times (three event ids, as Stripe re-sends) — posts ONE customer payment: Dr Stripe Clearing
1,017.00 / Cr AR, allocated to the invoice (balance 0, status paid), AR down by exactly 1,017.00,
method "Visa •••• 4242"; processing marks a PAD payment pending without touching AR; a failure
records Stripe's message; a payment arriving after the invoice was paid another way becomes the
customer's credit; the failed counter and the disconnect check see these payments.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings
from django.utils import timezone

from numo9.ledger.models import JournalLine
from numo9.payments.disconnect import pending_payments
from numo9.payments.health import health_card
from numo9.payments.intents import prepare_intent
from numo9.payments.paylinks import issue_link
from numo9.payments.resolver import resolve
from numo9.sales.current import open_balance
from numo9.sales.models import CustomerCredit, CustomerPayment
from numo9.sales.receipts import ar_account, receive_payment
from numo9.tenancy.context import org_context
from tests.paylink_helpers import DAY, intent_event, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = invoice_books()
    revise_to(made)
    _link, made["token"] = issue_link(made["invoice"])
    return made


def ar(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        return D(gl_balance(books["org"], ar_account()))


def test_a_replayed_success_posts_one_payment(books: dict[str, Any]) -> None:
    payment, _s = prepare_intent(resolve(books["token"]))
    before = ar(books)
    outcomes = [intent_event(books, payment, "succeeded") for _ in range(3)]
    assert outcomes == ["processed"] * 3
    org = books["org"]
    with org_context(org):
        payment.refresh_from_db()
        assert CustomerPayment.objects.count() == 1
        posted = payment.d05_payment
        assert posted is not None and posted.amount == D("1017.00")
        assert posted.bank_account == books["gateway"].clearing_account
        assert posted.reference == f"Stripe {payment.payment_intent_id}"
        lines = JournalLine.objects.filter(entry=posted.journal_entry).select_related("account")
        clearing = books["gateway"].clearing_account.gl_account
        assert {(row.account_id, row.debit, row.credit) for row in lines} == {
            (clearing.id, D("1017.00"), D("0")),
            (ar_account().id, D("0"), D("1017.00")),
        }
        books["invoice"].refresh_from_db()
        assert open_balance(books["invoice"]) == D("0.00") and books["invoice"].status == "paid"
    assert before - ar(books) == D("1017.00")
    assert (payment.status, payment.method, payment.method_detail) == (
        "succeeded",
        "card",
        "Visa •••• 4242",
    )
    assert payment.clearing_amount == D("1017.00") and payment.succeeded_at is not None
    assert resolve(books["token"]).state == "paid"


def test_processing_then_failure(books: dict[str, Any]) -> None:
    payment, _s = prepare_intent(resolve(books["token"]))
    before = ar(books)
    intent_event(books, payment, "processing")
    payment.refresh_from_db()
    assert (payment.status, payment.method_detail) == ("processing", "Td Canada Trust •••• 6789")
    assert ar(books) == before  # AR reduced only on success
    assert pending_payments(books["gateway"])["count"] == 1
    intent_event(books, payment, "payment_failed")
    payment.refresh_from_db()
    assert payment.status == "failed" and payment.failure_message == "Your card was declined."
    assert health_card(books["org"])["figures"]["failed_30_days"] == 1
    assert pending_payments(books["gateway"])["count"] == 0
    intent_event(books, payment, "processing")  # the payer retried with another method
    payment.refresh_from_db()
    assert payment.status == "processing"


def test_paid_another_way_meanwhile_becomes_credit(books: dict[str, Any]) -> None:
    payment, _s = prepare_intent(resolve(books["token"]))
    receive_payment(books["customer"], books["bank"], DAY, D("1017.00"), books["owner"])
    intent_event(books, payment, "succeeded")
    with org_context(books["org"]):
        payment.refresh_from_db()
        credit = CustomerCredit.objects.get(payment=payment.d05_payment)
        assert credit.amount == D("1017.00") and credit.source == "prepayment"
    assert payment.succeeded_at is not None and timezone.now() >= payment.succeeded_at
