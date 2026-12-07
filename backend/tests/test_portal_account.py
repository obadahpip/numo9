"""O-05-T09 — the portal's subscription & package panel. Acceptance: "Equals U-03 resolution"
(gap-41: the package is visible) — the panel's mode, reason, package, products, read-only products,
trial days and founding flag are the entitlements bootstrap's (U-03-T09), and its feature matrix
marks exactly the resolved feature keys as included; renewal and Numo9 invoices come from the U-04
billing overview."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.utils import timezone

from numo9.billing.models import PlatformInvoice
from numo9.entitlements.engine import resolve_entitlements
from numo9.entitlements.models import SubscriptionStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, payroll_keys, subscribe
from tests.portal_helpers import browser, portal_world

pytestmark = pytest.mark.django_db


def _world(status: str = SubscriptionStatus.TRIALING) -> dict[str, Any]:
    payroll_keys()
    w = portal_world()
    org = w["org"]
    essentials = package("essentials", ["accounting", "tax"], name="Essentials")
    subscribe(
        org,
        essentials,
        status=status,
        interval="month",
        current_period_end=timezone.now() + dt.timedelta(days=9, hours=2),
    )
    with org_context(org):
        PlatformInvoice.objects.create(
            organisation=org,
            stripe_invoice_id="in_test_1",
            number="N9-0001",
            status="paid",
            total_cents=4900,
            amount_paid_cents=4900,
            issued_at=timezone.now() - dt.timedelta(days=20),
            pdf_url="https://files.example/in_test_1.pdf",
        )
    return w


@pytest.mark.gap("gap-41")
def test_panel_equals_the_u03_resolution() -> None:
    w = _world()
    org, owner = w["org"], w["owner"]
    client = browser(owner)
    body = client.get(f"/api/v1/o/{org.public_id}/portal/account").json()
    boot = client.get(f"/api/v1/o/{org.public_id}/entitlements").json()
    mine = body["entitlements"]
    for name in mine:
        assert mine[name] == boot[name], name
    assert mine["package"] == "essentials" and mine["package_name"] == "Essentials"
    assert mine["reason"] == "trialing" and mine["trial_days_left"] == 9
    resolved = resolve_entitlements(org)
    assert set(mine["products"]) == set(resolved.products) >= {"accounting", "tax", "portal"}
    included = {f["key"] for p in body["matrix"] for f in p["features"] if f["included"]}
    listed = {f["key"] for p in body["matrix"] for f in p["features"]}
    assert included == set(resolved.features) & listed
    products = {p["code"]: p for p in body["matrix"]}
    assert products["accounting"]["included"] and not products["payroll"]["included"]
    assert products["payroll"]["packages"] == boot["packages_by_product"].get("payroll", [])
    assert products["portal"]["included"] and products["portal"]["kind"] == "free_set"
    assert body["subscription"]["status"] == "trialing"
    assert body["subscription"]["package"]["code"] == "essentials"
    assert [i["number"] for i in body["invoices"]] == ["N9-0001"]
    assert body["founding"] is None and body["compare_href"] == "/pricing"


def test_only_people_who_see_billing_open_the_panel() -> None:
    w = _world()
    url = f"/api/v1/o/{w['org'].public_id}/portal/account"
    assert browser(w["sales"]).get(url).status_code == 403
    admin = w["other_owner"]
    OrganisationMember.objects.create(organisation=w["org"], user=admin, role="admin")
    assert browser(admin).get(url).status_code == 403  # billing is owner-only (U-04-T16)


def test_a_read_only_organisation_still_reads_its_panel() -> None:
    w = _world(status=SubscriptionStatus.CANCELLED)
    body = browser(w["owner"]).get(f"/api/v1/o/{w['org'].public_id}/portal/account").json()
    assert body["entitlements"]["mode"] == "read_only"
    assert body["entitlements"]["reason"] == "cancelled"
