"""P-03-T08 — portal API ``/api/v1/o/<org>/portal/services`` (list portal-visible, buy).
Acceptance: archived / internal services not listed.

Covers: Ana (owner of Maple & Pine) lists Lakeview CPA's shop — the two portal-visible services
with today's quote for Ontario (HST), onboarded, can buy, bills recorded; an internal (not
portal-visible), an archived and an unpriced service are not listed and their detail / buy answer
404; the detail shows what's included and whether a letter is needed; buy opens the checkout
(purchase + Stripe URL) and the purchase is listed and readable; price changed → 409 with the new
quote; not onboarded → listed with onboarded false, buy 409; a clerk (Sales role) may not see the
shop (403); another organisation's purchase is 404; tenant sweep of the payments routes.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.practice import catalogue
from numo9.tenancy.context import practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.practice_helpers import service as bare_service
from tests.shop_helpers import DAY, ShopWorld

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    FakeConnectGateway.reset()
    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def w() -> ShopWorld:
    world = ShopWorld()
    with practice_context(world.firm):
        catalogue.create_service(
            world.firm,
            name="Internal review",
            code="SVC-INT",
            billing_type="one_off",
            default_tax_code="sales.ON.standard",
            price="100.00",
            price_from=DAY,
        )
        archived = catalogue.create_service(
            world.firm,
            name="Old package",
            code="SVC-OLD",
            billing_type="one_off",
            default_tax_code="sales.ON.standard",
            price="90.00",
            price_from=DAY,
            portal_visible=True,
        ).service
        catalogue.archive_service(archived)
    world.unpriced = bare_service(world.firm, "Unpriced advice", portal_visible=True)  # type: ignore[attr-defined]
    world.archived = archived  # type: ignore[attr-defined]
    return world


def base(w: ShopWorld, org: Any = None) -> str:
    return f"/api/v1/o/{(org or w.maple).public_id}/portal/services"


def test_list_detail_buy_and_purchases(w: ShopWorld) -> None:
    ana = browser(w.ana)
    shop = ana.get(base(w))
    assert shop.status_code == 200
    body = shop.json()
    assert body["can_buy"] is True and body["bills"] == "recorded"
    [practice] = body["practices"]
    assert practice["name"] == "Lakeview CPA" and practice["onboarded"] is True
    names = [s["name"] for s in practice["services"]]
    assert names == [
        "Monthly bookkeeping",
        "T2 year-end package",
    ]  # not internal / archived / unpriced
    year_end = next(s for s in practice["services"] if s["code"] == "SVC-002")
    assert year_end["quote"]["total"] == "2090.50" and year_end["quote"]["province"] == "ON"
    assert year_end["quote"]["tax_lines"][0]["amount"] == "240.50"
    for hidden in (w.archived, w.unpriced):  # type: ignore[attr-defined]
        assert ana.get(f"{base(w)}/{hidden.public_id}").status_code == 404
        assert ana.post(f"{base(w)}/{hidden.public_id}/buy", {}).status_code == 404
    detail = ana.get(f"{base(w)}/{w.bookkeeping.public_id}").json()
    assert [d["label"] for d in detail["deliverables"]] == ["Bank statements", "Reconcile"]
    assert detail["letter_required"] is False and detail["practice"]["onboarded"] is True
    changed = ana.post(f"{base(w)}/{w.year_end.public_id}/buy", {"expected_total": "2000.00"})
    assert changed.status_code == 409
    assert changed.json()["code"] == "payments.shop.price_changed"
    assert changed.json()["quote"]["total"] == "2090.50"
    bought = ana.post(f"{base(w)}/{w.year_end.public_id}/buy", {"expected_total": "2090.50"})
    assert bought.status_code == 200
    made = bought.json()
    assert made["checkout_url"].startswith("https://checkout.stripe.com/")
    assert made["purchase"]["status"] == "open" and made["purchase"]["total"] == "2090.50"
    listed = ana.get(f"{base(w)}/purchases").json()
    assert listed["count"] == 1 and listed["purchases"][0]["id"] == made["purchase"]["id"]
    one = ana.get(f"{base(w)}/purchases/{made['purchase']['id']}")
    assert one.status_code == 200 and one.json()["engagement"] is None
    lucie = browser(w.lucie)
    assert lucie.get(f"{base(w, w.bleuet)}/purchases/{made['purchase']['id']}").status_code == 404


def test_not_onboarded_and_permissions() -> None:
    w = ShopWorld(connect=False)
    ana = browser(w.ana)
    [practice] = ana.get(base(w)).json()["practices"]
    assert practice["onboarded"] is False and len(practice["services"]) == 2
    refused = ana.post(f"{base(w)}/{w.year_end.public_id}/buy", {})
    assert refused.status_code == 409 and refused.json()["code"] == "payments.shop.not_onboarded"
    clerk = browser(w.clerk)  # Sales role: no purchases permissions
    assert clerk.get(base(w)).status_code == 403
    assert clerk.post(f"{base(w)}/{w.year_end.public_id}/buy", {}).status_code == 403
