"""P-04-T04 — SetupIntent flow (ACSS Debit with instant or micro-deposit verification; card)
through the public tokenised mandate link. Acceptance: a test-mode mandate becomes active.

Covers: send_setup_link → a setup_pending mandate holding only the link's hash, the contact
emailed in its language (EN / FR template) with /mandate/<token>, audited; a second link makes the
first one expire; the public page (no sign-in) shows the organisation, the contact and the methods
(PAD and card when turned on), no email or bank data; POST setup → ONE SetupIntent on the connected
account for the contact's Stripe Customer (off-session; PAD in CAD with automatic verification)
— asked twice, the same one; the payer authorizes in Stripe (test-mode fake) → the status poll
makes the mandate ACTIVE with the payment method, the PAD mandate id, "Td Canada Trust" and 6789
only; micro-deposits → verification_pending, then active; a card setup → Visa 4242; a used,
expired or unknown link is refused; the real SDK sends the SetupIntent with Stripe-Account,
Idempotency-Key, usage off_session and the PAD options (mocked Stripe HTTP).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs

import pytest
import responses
from django.core.cache import cache
from django.test import Client, override_settings
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.contacts.models import ContactPerson
from numo9.notifications.models import EmailMessage
from numo9.payments.gateway import StripeConnectGateway
from numo9.payments.mandates import send_setup_link
from numo9.payments.models import PaymentMandate
from numo9.payments.paylinks import hash_token
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def books_for(language: str = "en-ca") -> dict[str, Any]:
    made = invoice_books()
    gateway = made["gateway"]
    gateway.methods_enabled = ["card", "wallets", "acss_debit"]
    gateway.save()
    with org_context(made["org"]):
        customer = made["customer"]
        customer.language = language
        customer.save()
        ContactPerson.objects.create(
            organisation=made["org"],
            contact=customer,
            first_name="Luc",
            email="ap@birchlane.ca",
            include_in_emails=True,
            is_primary=True,
        )
    return made


def token_of(url: str) -> str:
    return url.rsplit("/mandate/", 1)[1]


def calls(name: str) -> list[dict[str, Any]]:
    return [p for n, p in FakeConnectGateway.calls if n == name]


def test_pad_mandate_becomes_active() -> None:
    books = books_for()
    org, customer = books["org"], books["customer"]
    mandate, url = send_setup_link(customer, books["owner"])
    token = token_of(url)
    assert mandate.status == "setup_pending" and mandate.setup_token_hash == hash_token(token)
    with org_context(org):
        email = EmailMessage.objects.get(kind="payments.mandate_setup")
        assert AuditEvent.objects.filter(action="payments.mandate.setup_link_sent").exists()
    assert email.to_email == "ap@birchlane.ca" and url in email.text_body
    assert "Set up automatic payments" in email.html_body
    client = Client()
    body = client.get(f"/api/v1/public/mandate/{token}").json()
    assert body["state"] == "ready" and body["methods"] == ["acss_debit", "card"]
    assert body["contact"] == customer.display_name and body["available"] is True
    assert "ap@birchlane.ca" not in str(body)
    setup = client.post(
        f"/api/v1/public/mandate/{token}/setup", {"method": "acss_debit"}, "application/json"
    )
    assert setup.status_code == 200 and setup.json()["client_secret"].endswith("_secret_s")
    again = client.post(
        f"/api/v1/public/mandate/{token}/setup", {"method": "acss_debit"}, "application/json"
    )
    assert again.json()["client_secret"] == setup.json()["client_secret"]
    [created, _second] = calls("create_setup_intent")
    assert created["account"] == books["gateway"].stripe_account_id
    assert created["methods"] == ["acss_debit"] and created["customer"].startswith("cus_")
    assert created["idempotency_key"] == f"numo9-setup-{mandate.public_id}-acss_debit"
    assert len({c["customer"] for c in calls("create_setup_intent")}) == 1
    with org_context(org):
        mandate.refresh_from_db()
    FakeConnectGateway.complete_setup(mandate.setup_intent_id)
    status = client.get(f"/api/v1/public/mandate/{token}/status").json()
    assert status["state"] == "active"
    assert status["mandate"] == {
        "method": "acss_debit",
        "status": "active",
        "display_last4": "6789",
        "bank_name": "Td Canada Trust",
    }
    with org_context(org):
        mandate.refresh_from_db()
    assert mandate.payment_method_id.startswith("pm_") and mandate.mandate_id.startswith("mandate_")
    assert mandate.authorized_at is not None and mandate.stripe_customer_id.startswith("cus_")
    # the used link can't start another setup
    used = client.post(
        f"/api/v1/public/mandate/{token}/setup", {"method": "card"}, "application/json"
    )
    assert used.status_code == 409


def test_microdeposits_then_active_and_card_replaces_nothing() -> None:
    books = books_for("fr-ca")
    customer, org = books["customer"], books["org"]
    first, first_url = send_setup_link(customer)
    mandate, url = send_setup_link(customer)
    client = Client()
    assert client.get(f"/api/v1/public/mandate/{token_of(first_url)}").json()["state"] == "expired"
    with org_context(org):
        email = EmailMessage.objects.filter(kind="payments.mandate_setup").order_by("-id").first()
    assert email is not None and "Configurez les paiements automatiques" in email.html_body
    token = token_of(url)
    client.post(
        f"/api/v1/public/mandate/{token}/setup", {"method": "acss_debit"}, "application/json"
    )
    with org_context(org):
        mandate.refresh_from_db()
    FakeConnectGateway.complete_setup(mandate.setup_intent_id, microdeposits=True)
    pending = client.get(f"/api/v1/public/mandate/{token}/status").json()
    assert pending["state"] == "verification_pending"
    FakeConnectGateway.complete_setup(mandate.setup_intent_id)
    assert client.get(f"/api/v1/public/mandate/{token}/status").json()["state"] == "active"
    card, card_url = send_setup_link(customer)
    client.post(
        f"/api/v1/public/mandate/{token_of(card_url)}/setup", {"method": "card"}, "application/json"
    )
    with org_context(org):
        card.refresh_from_db()
    FakeConnectGateway.complete_setup(card.setup_intent_id, card=True)
    shown = client.get(f"/api/v1/public/mandate/{token_of(card_url)}/status").json()["mandate"]
    assert shown == {
        "method": "card",
        "status": "active",
        "display_last4": "4242",
        "bank_name": "Visa",
    }
    with org_context(org):
        assert PaymentMandate.objects.filter(contact=customer, status="active").count() == 2


def test_bad_links_and_methods() -> None:
    books = books_for()
    mandate, url = send_setup_link(books["customer"])
    client = Client()
    token = token_of(url)
    bad = client.post(
        f"/api/v1/public/mandate/{token}/setup", {"method": "sepa"}, "application/json"
    )
    assert bad.status_code == 400
    with org_context(books["org"]):
        PaymentMandate.objects.filter(pk=mandate.pk).update(
            setup_expires_at=timezone.now() - dt.timedelta(minutes=1)
        )
    assert client.get(f"/api/v1/public/mandate/{token}").json()["state"] == "expired"
    assert client.get("/api/v1/public/mandate/" + "x" * 43).status_code == 404


def test_the_sdk_creates_an_off_session_pad_setup_intent() -> None:
    with (
        override_settings(
            STRIPE_SECRET_KEY="sk_test_" + "p" * 24,
            STRIPE_API_BASE="",
            NUMO9_STRIPE_NETWORK_RETRIES=0,
        ),
        responses.RequestsMock() as mock,
    ):
        mock.post(
            "https://api.stripe.com/v1/setup_intents",
            json={"id": "seti_1", "object": "setup_intent", "client_secret": "seti_1_secret"},
        )
        StripeConnectGateway().create_setup_intent(
            "acct_1QmapleTEST0001",
            customer="cus_1",
            methods=["acss_debit"],
            metadata={"numo9_mandate": "m"},
            idempotency_key="numo9-setup-m-acss_debit",
        )
        request = mock.calls[0].request
    assert request.headers["Stripe-Account"] == "acct_1QmapleTEST0001"
    assert request.headers["Idempotency-Key"] == "numo9-setup-m-acss_debit"
    sent = parse_qs(str(request.body))
    assert sent["usage"] == ["off_session"] and sent["customer"] == ["cus_1"]
    assert sent["payment_method_options[acss_debit][currency]"] == ["cad"]
    assert sent["payment_method_options[acss_debit][verification_method]"] == ["automatic"]
