"""P-04-T03 — one Stripe Customer per contact on the connected account (idempotent create).
Acceptance: one customer per contact.

Covers: ensure_customer creates the Customer on the connected account (name, the contact's
billing email, metadata) and stores it; calling it again returns the stored row without calling
Stripe; a lost row (simulated by deleting it) is re-created with the SAME idempotency key, so Stripe
answers the same customer; a second contact gets its own; the database refuses a second customer
row for the same contact; the real SDK sends Stripe-Account and Idempotency-Key (mocked Stripe
HTTP).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs

import pytest
import responses
from django.db import IntegrityError, transaction
from django.test import override_settings

from numo9.contacts.models import ContactPerson
from numo9.payments.customers import ensure_customer
from numo9.payments.gateway import StripeConnectGateway
from numo9.payments.models import ConnectCustomer
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def creates() -> list[dict[str, Any]]:
    return [p for n, p in FakeConnectGateway.calls if n == "create_customer"]


def test_one_customer_per_contact() -> None:
    books = invoice_books()
    org, customer, gateway = books["org"], books["customer"], books["gateway"]
    with org_context(org):
        ContactPerson.objects.create(
            organisation=org,
            contact=customer,
            first_name="Luc",
            email="ap@birchlane.ca",
            include_in_emails=True,
            is_primary=True,
        )
    first = ensure_customer(customer, gateway)
    assert ensure_customer(customer, gateway).pk == first.pk
    [call] = creates()
    assert call["account"] == gateway.stripe_account_id and call["email"] == "ap@birchlane.ca"
    assert call["metadata"] == {
        "numo9_org": str(org.public_id),
        "numo9_contact": str(customer.public_id),
    }
    assert call["idempotency_key"] == f"numo9-customer-{gateway.public_id}-{customer.public_id}"
    # the row is lost: re-created with the same key → Stripe answers the same customer
    with org_context(org):
        ConnectCustomer.objects.filter(pk=first.pk).delete()
    again = ensure_customer(customer, gateway)
    assert again.customer_id == first.customer_id and len(creates()) == 2
    assert creates()[1]["idempotency_key"] == call["idempotency_key"]
    other = ensure_customer(books["customers"]["QC"], gateway)
    assert other.customer_id != first.customer_id
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        ConnectCustomer.objects.create(
            organisation=org, contact=customer, gateway=gateway, customer_id="cus_other"
        )
    with org_context(org):
        assert ConnectCustomer.objects.filter(contact=customer).count() == 1


def test_the_sdk_creates_the_customer_on_the_connected_account() -> None:
    with (
        override_settings(
            STRIPE_SECRET_KEY="sk_test_" + "p" * 24,
            STRIPE_API_BASE="",
            NUMO9_STRIPE_NETWORK_RETRIES=0,
        ),
        responses.RequestsMock() as mock,
    ):
        mock.post(
            "https://api.stripe.com/v1/customers",
            json={"id": "cus_1", "object": "customer"},
        )
        made = StripeConnectGateway().create_customer(
            "acct_1QmapleTEST0001",
            name="Birch Lane Bakery Ltd.",
            email="ap@birchlane.ca",
            metadata={"numo9_contact": "c"},
            idempotency_key="numo9-customer-g-c",
        )
        request = mock.calls[0].request
    assert made["id"] == "cus_1"
    assert request.headers["Stripe-Account"] == "acct_1QmapleTEST0001"
    assert request.headers["Idempotency-Key"] == "numo9-customer-g-c"
    sent = parse_qs(str(request.body))
    assert sent["name"] == ["Birch Lane Bakery Ltd."] and sent["email"] == ["ap@birchlane.ca"]
