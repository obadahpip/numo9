"""P-02-T05 — PaymentIntent on the connected account (direct charge), amount = balance snapshot,
metadata, idempotency key ``org:rev:balance_hash``. Acceptance: two calls → the same intent.

Covers: the first call creates one intent for the current revision's balance (113000 cents, CAD,
card + PAD, metadata with the organisation, invoice, revision, number and key) and an
OnlinePayment; a second call (refresh / second tab) returns the same intent without creating
another; after a revision the balance changes → a new intent for the new key; partial amounts only
when the link allows them, never above the balance; a restricted gateway → 503 unavailable; a paid
invoice → not payable; the real SDK sends the Stripe-Account header (direct charge), the
idempotency key and no application fee at 0 bps (mocked Stripe HTTP).
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs

import pytest
import responses
from django.test import override_settings

from numo9.i18n.errors import CatalogueError
from numo9.payments.gateway import StripeConnectGateway
from numo9.payments.intents import prepare_intent
from numo9.payments.models import OnlinePayment
from numo9.payments.paylinks import issue_link
from numo9.payments.resolver import resolve
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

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
    gateway = made["gateway"]
    gateway.methods_enabled = ["card", "wallets", "acss_debit"]
    gateway.save()
    return made


def creates() -> list[dict[str, Any]]:
    return [p for n, p in FakeConnectGateway.calls if n == "create_payment_intent"]


def test_two_calls_return_the_same_intent(books: dict[str, Any]) -> None:
    _link, token = issue_link(books["invoice"])
    first, secret = prepare_intent(resolve(token))
    second, again = prepare_intent(resolve(token))
    assert first.pk == second.pk and first.payment_intent_id == second.payment_intent_id
    assert secret == again and secret.endswith("_secret_x")
    [call] = creates()
    revision = books["invoice"].current_revision
    assert call["account"] == books["gateway"].stripe_account_id
    assert (call["amount"], call["currency"], call["methods"]) == (
        113000,
        "CAD",
        ["card", "acss_debit"],
    )
    assert call["metadata"]["numo9_invoice"] == str(books["invoice"].public_id)
    assert call["metadata"]["numo9_revision"] == str(revision.public_id)
    assert call["idempotency_key"] == f"numo9-pay-{first.idempotency_key}"
    assert first.idempotency_key.startswith(f"{books['org'].public_id}:{revision.public_id}:")
    assert (first.amount, first.balance_snapshot, first.status) == (
        D("1130.00"),
        D("1130.00"),
        "requires_payment",
    )


def test_a_revision_makes_a_new_intent_and_partial_rules(books: dict[str, Any]) -> None:
    link, token = issue_link(books["invoice"])
    first, _s = prepare_intent(resolve(token))
    revise_to(books)
    second, _s = prepare_intent(resolve(token))
    assert second.pk != first.pk and second.amount == D("1017.00")
    with pytest.raises(CatalogueError) as refused:
        prepare_intent(resolve(token), D("100.00"))  # partial not allowed on this link
    assert refused.value.get_codes() == "payments.pay.amount_invalid"
    link.allow_partial = True
    with org_context(books["org"]):
        link.save()
    part, _s = prepare_intent(resolve(token), D("100.00"))
    assert part.amount == D("100.00") and part.balance_snapshot == D("1017.00")
    with pytest.raises(CatalogueError):
        prepare_intent(resolve(token), D("1017.01"))
    with org_context(books["org"]):
        assert OnlinePayment.objects.count() == 3


def test_unavailable_and_not_payable(books: dict[str, Any]) -> None:
    _link, token = issue_link(books["invoice"])
    gateway = books["gateway"]
    gateway.status, gateway.charges_enabled = "restricted", False
    gateway.save()
    with pytest.raises(CatalogueError) as down:
        prepare_intent(resolve(token))
    assert down.value.status_code == 503 and down.value.get_codes() == "payments.pay.unavailable"
    from numo9.sales.receipts import receive_payment
    from tests.paylink_helpers import DAY

    receive_payment(books["customer"], books["bank"], DAY, D("1130.00"), books["owner"])
    with pytest.raises(CatalogueError) as paid:
        prepare_intent(resolve(token))
    assert paid.value.get_codes() == "payments.pay.not_payable"


def test_the_sdk_sends_a_direct_charge() -> None:
    with (
        override_settings(
            STRIPE_SECRET_KEY="sk_test_" + "p" * 24,
            STRIPE_API_BASE="",
            NUMO9_STRIPE_NETWORK_RETRIES=0,
        ),
        responses.RequestsMock() as mock,
    ):
        mock.post(
            "https://api.stripe.com/v1/payment_intents",
            json={
                "id": "pi_1",
                "object": "payment_intent",
                "client_secret": "pi_1_secret_y",
                "status": "requires_payment_method",
            },
        )
        made = StripeConnectGateway().create_payment_intent(
            "acct_1QmapleTEST0001",
            amount=101700,
            currency="CAD",
            methods=["card", "acss_debit"],
            metadata={"numo9_key": "k"},
            idempotency_key="numo9-pay-k",
        )
        request = mock.calls[0].request
    assert made["id"] == "pi_1"
    assert request.headers["Stripe-Account"] == "acct_1QmapleTEST0001"
    assert request.headers["Idempotency-Key"] == "numo9-pay-k"
    sent = parse_qs(str(request.body))
    assert sent["amount"] == ["101700"] and sent["currency"] == ["cad"]
    assert sent["payment_method_types[0]"] == ["card"] and sent["payment_method_types[1]"] == [
        "acss_debit"
    ]
    assert "application_fee_amount" not in sent
    assert sent["payment_method_options[acss_debit][mandate_options][transaction_type]"] == [
        "business"
    ]
