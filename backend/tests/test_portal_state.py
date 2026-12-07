"""O-05-T15 — trial / grace / read-only: the portal explains the state (session ``state`` drives
the banners) and never blocks reading. Acceptance: "Read-only org can still view and export" —
with the subscription cancelled every portal read answers 200, writes answer the explicit 402
``entitlement.organisation_read_only``, and the data export stays open (U-04 export endpoint)."""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from numo9.entitlements.models import SubscriptionStatus
from tests.entitlement_helpers import package, subscribe
from tests.portal_helpers import browser, portal_world

pytestmark = pytest.mark.django_db


def test_read_only_org_can_still_view_and_export() -> None:
    w = portal_world(chart=True)
    org = w["org"]
    subscribe(org, package("essentials", ["accounting"]), status=SubscriptionStatus.CANCELLED)
    owner = browser(w["owner"])
    base = f"/api/v1/o/{org.public_id}/portal/"
    state = owner.get(base + "session").json()["state"]
    assert (state["mode"], state["reason"]) == ("read_only", "cancelled")
    for path in ("home", "invoices", "account", "threads", "approvals", "signatures"):
        assert owner.get(base + path).status_code == 200, path
    write = owner.post(
        base + "threads", {"subject": "Hi", "body": "Hello"}, content_type="application/json"
    )
    assert write.status_code == 402
    assert write.json()["code"] == "entitlement.organisation_read_only"
    export = owner.get(f"/api/v1/o/{org.public_id}/billing/export")
    assert export.status_code == 200  # exports stay open while read-only (U-03-T08)


def test_trial_and_grace_states_for_the_banners() -> None:
    w = portal_world()
    org = w["org"]
    plan = package("essentials", ["accounting"])
    subscribe(
        org,
        plan,
        status=SubscriptionStatus.TRIALING,
        current_period_end=timezone.now() + dt.timedelta(days=5, hours=3),
    )
    state = browser(w["sales"]).get(f"/api/v1/o/{org.public_id}/portal/session").json()["state"]
    assert (state["mode"], state["reason"], state["trial_days_left"]) == ("full", "trialing", 5)
    other = w["other"]
    subscribe(other, plan, status=SubscriptionStatus.PAST_DUE)
    grace = browser(w["other_owner"]).get(f"/api/v1/o/{other.public_id}/portal/session").json()
    assert grace["state"]["reason"] == "past_due" and grace["state"]["grace_until"]
