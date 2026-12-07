"""P-03-T06 — engagement auto-creation (O-02) from the purchase: engaged (the purchase is the
acceptance), or the letter sent for signature when the practice requires one. Acceptance:
engagement linked.

Covers: Ana buys the T2 year-end package → ENG-0001 for Maple & Pine, titled with the service, one
line at the price paid (1,850.00), engaged with the reason "Bought and paid in the portal…"
(via purchase), linked both ways (purchase.engagement; the engagement's invoice = the purchase's
invoice, so it is never billed twice); a replay makes no second engagement; a practice with its
own letter template → the letter is issued and the engagement waits for the owner's signature; a
price changed between checkout and payment keeps the price paid with its reason.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings

from numo9.payments.checkout import start_checkout
from numo9.payments.models import ServicePurchase
from numo9.practice import catalogue
from numo9.practice.billing import bill
from numo9.practice.models import Engagement, EngagementLine, EngagementTransition
from numo9.tenancy.context import practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.shop_helpers import DAY, ShopWorld, checkout_event

pytestmark = pytest.mark.django_db
D = Decimal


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
    from numo9.tenancy.context import org_context

    for org in (world.maple, world.bleuet):  # no client charts here: the bill step is off
        with org_context(org):
            row = get_settings(org)
            row.service_purchase_bills = False
            row.save()
    return world


def paid(w: ShopWorld) -> ServicePurchase:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    checkout_event(w, purchase)
    checkout_event(w, purchase)
    with practice_context(w.firm):
        found: ServicePurchase = ServicePurchase.objects.get(pk=purchase.pk)
    return found


def test_the_purchase_engages(w: ShopWorld) -> None:
    purchase = paid(w)
    with practice_context(w.firm):
        [engagement] = Engagement.objects.all()
        assert purchase.engagement_id == engagement.pk
        assert (engagement.number, engagement.title, engagement.status) == (
            "ENG-0001",
            "T2 year-end package",
            "engaged",
        )
        assert engagement.organisation == w.maple
        [line] = EngagementLine.objects.filter(engagement=engagement)
        assert (line.unit_price, line.quantity, line.override_reason) == (
            D("1850.00"),
            D("1.00"),
            "",
        )
        last = EngagementTransition.objects.filter(engagement=engagement).order_by("id").last()
        assert last is not None and last.via == "purchase" and "portal" in last.reason
        assert engagement.invoice_id == purchase.invoice.public_id  # type: ignore[union-attr]
        assert engagement.invoice_number == purchase.invoice_number
    with pytest.raises(ValidationError) as twice:
        bill(engagement)
    assert twice.value.code == "practice.engagement.already_billed"


def test_a_letter_when_the_practice_requires_one(w: ShopWorld, s3: str) -> None:
    from numo9.practice.letters import save_template

    save_template(w.firm, "Our letter", "We agree to {services}.", "Nous convenons : {services}.")
    purchase = paid(w)
    with practice_context(w.firm):
        engagement = Engagement.objects.get(pk=purchase.engagement_id)
        assert engagement.status == "awaiting_signature"
        assert engagement.letters.filter(status="sent").count() == 1


def test_price_changed_before_payment_keeps_the_price_paid(
    w: ShopWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    later = DAY + dt.timedelta(days=3)
    with practice_context(w.firm):
        catalogue.schedule_price(w.year_end, "1950.00", later)
    monkeypatch.setattr(catalogue, "today", lambda: later)
    checkout_event(w, purchase)
    with practice_context(w.firm):
        purchase.refresh_from_db()
        [line] = EngagementLine.objects.filter(engagement_id=purchase.engagement_id)
        assert line.unit_price == D("1850.00") and line.catalogue_price == D("1950.00")
        assert line.override_reason == "Price when bought in the portal"
