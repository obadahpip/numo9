"""P-03-T03 — Checkout session creation on the practice's Connect account with tax lines from
G-02, success / cancel URLs and an idempotency key. Acceptance: session created in test mode.

Covers: Ana (Maple & Pine, Ontario) buys the T2 year-end package (1,850.00): a Checkout session on
Lakeview CPA's connected account with the service line and HST 13 % 240.50 (total 2,090.50),
cards + PAD, success / cancel URLs back to the portal, metadata naming the purchase; the price and
tax are snapshotted on an open ServicePurchase and audited in the practice's log; a second click
returns the same session (same idempotency key, one Stripe call); an expired purchase gets a fresh
key; Quebec buyer → GST 5 % + QST 9.975 %; a practice without GST/HST registration charges no
tax; refusals: not portal-visible / archived / not served → unavailable, practice not onboarded,
no billing organisation, price changed since the page loaded (the new quote in the error); the
real SDK sends the session to Stripe with the Stripe-Account and Idempotency-Key headers.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs

import pytest
import responses
from django.test import override_settings
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.i18n.errors import CatalogueError
from numo9.payments.checkout import quote, start_checkout
from numo9.payments.gateway import StripeConnectGateway
from numo9.payments.models import PurchaseStatus, ServicePurchase
from numo9.practice import catalogue
from numo9.tenancy.context import practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.shop_helpers import DAY, ShopWorld

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    FakeConnectGateway.reset()
    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH, FRONTEND_URL="https://app.numo9.test"):
        yield


@pytest.fixture
def w() -> ShopWorld:
    return ShopWorld()


def calls(name: str) -> list[dict[str, Any]]:
    return [params for call, params in FakeConnectGateway.calls if call == name]


def refused(code: str, *args: object, **kwargs: object) -> CatalogueError:
    with pytest.raises(CatalogueError) as caught:
        start_checkout(*args, **kwargs)  # type: ignore[arg-type]
    assert caught.value.get_codes() == code
    return caught.value


def test_a_session_is_created_on_the_practice_account(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana, expected_total=D("2090.50"))
    assert purchase.status == PurchaseStatus.OPEN
    assert purchase.checkout_session_id and purchase.checkout_session_id.startswith("cs_test_")
    assert purchase.checkout_url.startswith("https://checkout.stripe.com/")
    assert (purchase.unit_price, purchase.subtotal, purchase.tax_total, purchase.total) == (
        D("1850.00"),
        D("1850.00"),
        D("240.50"),
        D("2090.50"),
    )
    assert purchase.tax_code == "sales.ON.standard" and purchase.province == "ON"
    assert [(line["kind"], line["rate"], line["amount"]) for line in purchase.tax_lines] == [
        ("hst", "13", "240.50")
    ]
    assert purchase.billing_organisation == w.books and purchase.gateway == w.gateway
    assert purchase.expires_at is not None and purchase.expires_at > timezone.now()
    [call] = calls("create_checkout_session")
    assert call["account"] == w.gateway.stripe_account_id
    assert [item["price_data"]["unit_amount"] for item in call["line_items"]] == [185000, 24050]
    assert call["line_items"][1]["price_data"]["product_data"]["name"].endswith("13 %")
    assert call["methods"] == ["card", "acss_debit"] and call["currency"] == "CAD"
    assert call["metadata"]["numo9_purchase"] == str(purchase.public_id)
    assert call["idempotency_key"] == f"numo9-checkout-{purchase.idempotency_key}"
    base = f"https://app.numo9.test/o/{w.maple.public_id}/portal/services"
    assert call["success_url"] == f"{base}/purchases/{purchase.public_id}?checkout=success"
    assert call["cancel_url"] == f"{base}/{w.year_end.public_id}?checkout=cancelled"
    assert call["customer_email"] == w.ana.email
    events = AuditEvent.objects.unscoped(reason="test: a practice's audit events")
    event = events.get(action="payments.service_purchase.started")
    assert event.practice_id == w.firm.pk and event.organisation_id is None
    assert event.meta["total"] == "2090.50"


def test_a_second_click_returns_the_same_session(w: ShopWorld) -> None:
    first = start_checkout(w.year_end, w.maple, w.ana)
    again = start_checkout(w.year_end, w.maple, w.ana)
    assert again.pk == first.pk and again.checkout_session_id == first.checkout_session_id
    assert len(calls("create_checkout_session")) == 1
    with practice_context(w.firm):
        ServicePurchase.objects.filter(pk=first.pk).update(
            expires_at=timezone.now() - dt.timedelta(hours=1)
        )
    fresh = start_checkout(w.year_end, w.maple, w.ana)
    first.refresh_from_db()
    assert first.status == PurchaseStatus.EXPIRED  # past its time: never handed out again
    assert fresh.pk != first.pk and fresh.idempotency_key == f"{first.idempotency_key}:2"
    assert fresh.checkout_session_id != first.checkout_session_id


def test_quebec_gets_gst_and_qst(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.bleuet, w.lucie)
    assert purchase.tax_code == "sales.QC.standard" and purchase.province == "QC"
    assert [(line["kind"], line["amount"]) for line in purchase.tax_lines] == [
        ("gst", "92.50"),
        ("qst", "184.54"),
    ]
    assert purchase.total == D("2127.04")


def test_quebec_without_qst_registration_gets_gst_only() -> None:
    w = ShopWorld(qst=False)
    offer = quote(w.year_end, w.bleuet, DAY)
    assert offer.tax_code == "sales.QC.gst" and offer.tax_total == D("92.50")


def test_a_practice_without_gst_registration_charges_no_tax(w: ShopWorld) -> None:
    from numo9.orgsettings.models import TaxRegistration
    from numo9.tenancy.context import org_context

    with org_context(w.books):
        TaxRegistration.objects.filter(type="rt").delete()
    offer = quote(w.year_end, w.maple, DAY)
    assert offer.tax_code == "sales.out_of_scope" and offer.tax_total == D("0.00")
    assert offer.total == D("1850.00")


def test_refusals(w: ShopWorld) -> None:
    error = refused(
        "payments.shop.price_changed", w.year_end, w.maple, w.ana, expected_total=D("2000.00")
    )
    assert error.extra == {"quote": quote(w.year_end, w.maple, DAY).as_dict()}
    with practice_context(w.firm):
        w.year_end.portal_visible = False
        w.year_end.save()
    refused("payments.shop.unavailable", w.year_end, w.maple, w.ana)
    with practice_context(w.firm):
        catalogue.archive_service(w.bookkeeping)
    w.bookkeeping.refresh_from_db()
    refused("payments.shop.unavailable", w.bookkeeping, w.maple, w.ana)
    with practice_context(w.firm):
        w.year_end.portal_visible = True
        w.year_end.save()
    from tests.workspace_helpers import client_org

    stranger = client_org(None, "Not served Ltd.")
    refused("payments.shop.unavailable", w.year_end, stranger, w.ana)
    assert calls("create_checkout_session") == []


def test_not_onboarded_and_no_billing_organisation() -> None:
    w = ShopWorld(connect=False)
    error = refused("payments.shop.not_onboarded", w.year_end, w.maple, w.ana)
    assert "Lakeview CPA" in str(error.detail) and "Contact your accountant" in str(error.detail)
    w.connect()
    w.gateway.status = "restricted"
    w.gateway.save(update_fields=["status"])
    refused("payments.shop.not_onboarded", w.year_end, w.maple, w.ana)
    w.gateway.status = "active"
    w.gateway.save(update_fields=["status"])
    from numo9.practice.settings import set_billing_organisation

    set_billing_organisation(w.firm, None)
    refused("payments.shop.no_billing_org", w.year_end, w.maple, w.ana)


def test_the_sdk_sends_the_session_to_stripe() -> None:
    with (
        override_settings(
            STRIPE_SECRET_KEY="sk_test_" + "p" * 24,
            STRIPE_API_BASE="",
            NUMO9_STRIPE_NETWORK_RETRIES=0,
        ),
        responses.RequestsMock() as mock,
    ):
        mock.post(
            "https://api.stripe.com/v1/checkout/sessions",
            json={"id": "cs_test_1", "object": "checkout.session", "url": "https://x"},
        )
        made = StripeConnectGateway().create_checkout_session(
            "acct_1QlakeviewTEST01",
            line_items=[
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": "cad",
                        "unit_amount": 185000,
                        "product_data": {"name": "T2"},
                    },
                }
            ],
            currency="CAD",
            methods=["card", "acss_debit"],
            metadata={"numo9_purchase": "p"},
            success_url="https://s",
            cancel_url="https://c",
            idempotency_key="numo9-checkout-k",
        )
        request = mock.calls[0].request
    assert made["id"] == "cs_test_1"
    assert request.headers["Stripe-Account"] == "acct_1QlakeviewTEST01"
    assert request.headers["Idempotency-Key"] == "numo9-checkout-k"
    sent = parse_qs(str(request.body))
    assert sent["mode"] == ["payment"] and sent["currency"] == ["cad"]
    assert sent["line_items[0][price_data][unit_amount]"] == ["185000"]
    assert sent["payment_intent_data[metadata][numo9_purchase]"] == ["p"]
    assert sent["payment_method_options[acss_debit][mandate_options][transaction_type]"] == [
        "business"
    ]
