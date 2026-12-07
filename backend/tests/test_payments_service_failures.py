"""P-03-T07 — failure / expiry handling (``checkout.session.expired``, async payment failed) →
status + notify. Acceptance: an expired session leaves no records.

Covers: Ana opens checkout and walks away → expired: no invoice, payment, bill, engagement or
contact anywhere, Ana is told in the app (link back to the service) and nothing else changes; a
second click afterwards opens a fresh session; a PAD debit refused → failed with Stripe's reason,
nothing recorded, Ana told; late failure / expiry events never downgrade a fulfilled purchase.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.test import override_settings

from numo9.notifications.models import Notification
from numo9.payments.checkout import start_checkout
from numo9.payments.models import OnlinePayment, ServicePurchase
from numo9.practice import catalogue
from numo9.practice.models import Engagement
from numo9.purchases.models import Bill
from numo9.sales.models import Invoice
from numo9.tenancy.context import org_context, practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.shop_helpers import DAY, ShopWorld, checkout_event

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    FakeConnectGateway.reset()
    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def w() -> ShopWorld:
    world = ShopWorld()
    from numo9.orgsettings.service import get_settings

    with org_context(world.maple):
        row = get_settings(world.maple)
        row.service_purchase_bills = False
        row.save()
    return world


def status(w: ShopWorld, purchase: ServicePurchase) -> str:
    with practice_context(w.firm):
        return str(ServicePurchase.objects.get(pk=purchase.pk).status)


def nothing_recorded(w: ShopWorld) -> None:
    with org_context(w.books):
        assert Invoice.objects.count() == 0 and OnlinePayment.objects.count() == 0
    with org_context(w.maple):
        assert Bill.objects.count() == 0
    with practice_context(w.firm):
        assert Engagement.objects.count() == 0


def notes(w: ShopWorld) -> list[Notification]:
    with org_context(w.maple):
        return list(Notification.objects.filter(recipient=w.ana).order_by("id"))


def test_an_expired_session_leaves_no_records(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    checkout_event(w, purchase, "expired")
    checkout_event(w, purchase, "expired")
    assert status(w, purchase) == "expired"
    nothing_recorded(w)
    [note] = notes(w)
    assert note.title_key == "notifications.shop.expired"
    assert note.link == f"/o/{w.maple.public_id}/portal/services/{w.year_end.public_id}"
    assert note.body_params["service"] == "T2 year-end package"
    fresh = start_checkout(w.year_end, w.maple, w.ana)
    assert fresh.pk != purchase.pk and fresh.status == "open"


def test_a_refused_debit_fails(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    checkout_event(w, purchase, payment_status="unpaid")  # PAD: processing
    session = FakeConnectGateway.sessions[str(purchase.checkout_session_id)]
    intent = session["payment_intent"]
    session["payment_intent"] = {
        "id": intent,
        "last_payment_error": {"message": "The account has insufficient funds."},
    }
    checkout_event(w, purchase, "async_payment_failed")
    with practice_context(w.firm):
        row = ServicePurchase.objects.get(pk=purchase.pk)
    assert row.status == "failed" and row.failure_message == "The account has insufficient funds."
    nothing_recorded(w)
    [note] = notes(w)
    assert note.title_key == "notifications.shop.failed"
    assert note.body_params["reason"] == "The account has insufficient funds."


def test_late_events_never_downgrade_a_fulfilled_purchase(w: ShopWorld) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    checkout_event(w, purchase)
    checkout_event(w, purchase, "expired")
    checkout_event(w, purchase, "async_payment_failed")
    assert status(w, purchase) == "fulfilled"
    assert not [n for n in notes(w) if n.title_key.startswith("notifications.shop.")]
