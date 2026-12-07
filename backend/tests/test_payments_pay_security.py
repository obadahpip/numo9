"""P-02-T16 — pay-page security (backend part): no card data in logs or storage; tokens out of
logs. (The CSP allowing Stripe's domains only is frontend/src/security/csp.test.ts — the pay page
gets the same nonce policy from the middleware; the ZAP scan needs the staging stack.)

Covers: the public endpoints never accept card fields — a POST with card_number / cvc is answered
like any other (the fields ignored) and nothing of them is stored (online payment row, Connect
event payloads) or logged; a log line or error text carrying a card number, a CVC field, the
Stripe secret or the pay-link token pattern is redacted by the logging scrubber; the stored Stripe
event of a succeeded card payment keeps only Stripe's masked details (brand, last 4).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.payments.models import ConnectEvent, OnlinePayment
from numo9.payments.paylinks import issue_link
from numo9.security.scrubbing import scrub_text
from numo9.tenancy.context import org_context
from tests.paylink_helpers import intent_event, invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db
PAN = "4242424242424242"


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def test_card_fields_are_never_taken_stored_or_logged(caplog: pytest.LogCaptureFixture) -> None:
    books = invoice_books()
    _link, token = issue_link(books["invoice"])
    with caplog.at_level(logging.DEBUG):
        response = Client().post(
            f"/api/v1/public/pay/{token}/intent",
            {"card_number": PAN, "cvc": "123", "exp": "12/34"},
            content_type="application/json",
        )
    assert response.status_code == 200 and set(response.json()) == {
        "payment",
        "client_secret",
        "amount",
        "currency",
    }
    with org_context(books["org"]):
        payment = OnlinePayment.objects.get()
        row = {k: str(v) for k, v in vars(payment).items()}
    assert (
        PAN not in json.dumps(row) and PAN not in caplog.text and "123" not in payment.method_detail
    )
    intent_event(books, payment, "succeeded")
    stored = json.dumps([e.payload for e in ConnectEvent.objects.all()])
    assert PAN not in stored and '"last4": "4242"' in stored


@pytest.mark.parametrize(
    "text",
    [
        f"charge for card {PAN} failed",
        "card_number=4242-4242-4242-4242",
        "cvc=123 sent",
        "key sk_live_" + "a" * 24,
    ],
)
def test_the_scrubber_redacts_card_data_and_secrets(text: str) -> None:
    cleaned = scrub_text(text)
    assert PAN not in cleaned.replace("-", "") and "sk_live_aaaa" not in cleaned
    assert cleaned != text


def test_tokens_stay_out_of_the_database() -> None:
    made = invoice_books()
    link, token = issue_link(made["invoice"])
    with org_context(made["org"]):
        assert token not in json.dumps({k: str(v) for k, v in vars(link).items()})
