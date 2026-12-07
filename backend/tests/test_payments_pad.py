"""P-02-T08 — PAD async handling: "payment pending" on the invoice; a failure reverses the
allocation and notifies the organisation and the payer. Acceptance: a failed PAD restores AR.

Covers: a processing PAD payment is pending on the invoice (count, amount) without reducing AR;
when it later succeeds AR drops by the amount; when the bank then returns it (payment_failed after
success) the D-05 payment is voided — AR back to where it was, the invoice owes 1,017.00 again —,
the online payment is failed, the owners and admins get "A pre-authorized debit … failed" and the
customer's billing contact gets an email in French (contact language fr-ca) with a new pay link; a
PAD that fails while still processing notifies without posting anything; a declined card notifies
nobody.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.contacts.models import ContactPerson
from numo9.notifications.models import EmailMessage, Notification
from numo9.payments.intents import prepare_intent
from numo9.payments.pad import pending_online
from numo9.payments.paylinks import issue_link
from numo9.payments.resolver import resolve
from numo9.sales.current import open_balance
from numo9.sales.posting import approve
from numo9.sales.receipts import ar_account
from numo9.tenancy.context import org_context
from tests.paylink_helpers import intent_event, invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal
PAD = {
    "latest_charge": {
        "id": "py_1",
        "payment_method_details": {
            "type": "acss_debit",
            "acss_debit": {"bank_name": "TD", "last4": "6789"},
        },
    }
}


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = invoice_books()
    revise_to(made)
    org = made["org"]
    with org_context(org):
        customer = made["customer"]
        customer.document_language = "fr-ca"
        customer.save()
        ContactPerson.objects.create(
            organisation=org,
            contact=customer,
            first_name="Luc",
            email="comptes@client.ca",
            include_in_emails=True,
            is_primary=True,
        )
    _link, token = issue_link(made["invoice"])
    made["payment"], _s = prepare_intent(resolve(token))
    return made


def ar(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        return D(gl_balance(books["org"], ar_account()))


def kinds(books: dict[str, Any], kind: str) -> list[tuple[str, str]]:
    with org_context(books["org"]):
        return list(EmailMessage.objects.filter(kind=kind).values_list("to_email", "subject"))


def test_a_failed_pad_restores_ar(books: dict[str, Any]) -> None:
    payment, start = books["payment"], ar(books)
    intent_event(books, payment, "processing", **PAD)
    with org_context(books["org"]):
        assert pending_online(books["invoice"]) == {"count": 1, "amount": "1017.00"}
    assert ar(books) == start
    intent_event(books, payment, "succeeded", **PAD)
    assert start - ar(books) == D("1017.00")
    intent_event(
        books, payment, "payment_failed", last_payment_error={"message": "Insufficient funds"}
    )
    assert ar(books) == start  # AR restored
    with org_context(books["org"]):
        payment.refresh_from_db()
        assert payment.status == "failed" and payment.d05_payment.status == "void"
        books["invoice"].refresh_from_db()
        assert open_balance(books["invoice"]) == D("1017.00")
        assert pending_online(books["invoice"])["count"] == 0
        notes = Notification.objects.filter(title_key="notifications.payments.pad_failed")
        assert notes.count() == 1  # the owner
    [(to, subject)] = kinds(books, "payments.pad_failed")
    assert to == "comptes@client.ca" and subject.startswith("Votre paiement bancaire de la facture")
    with org_context(books["org"]):
        body = EmailMessage.objects.get(kind="payments.pad_failed").text_body
    assert "Insufficient funds" in body and "/pay/" in body and "1\xa0017,00" in body


def test_failure_while_processing_posts_nothing_and_cards_notify_nobody(
    books: dict[str, Any],
) -> None:
    payment, start = books["payment"], ar(books)
    intent_event(books, payment, "processing", **PAD)
    intent_event(books, payment, "payment_failed")
    payment.refresh_from_db()
    assert payment.status == "failed" and payment.d05_payment is None and ar(books) == start
    assert len(kinds(books, "payments.pad_failed")) == 1
    second = approve(draft(books, [("1", "50.00", "sales.ON.standard")]), books["owner"])
    other, _s = prepare_intent(resolve(issue_link(second)[1]))
    intent_event(books, other, "payment_failed")  # a declined card
    assert len(kinds(books, "payments.pad_failed")) == 1
