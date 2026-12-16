"""Y-01-T37 — entitlement leak test from the app: an organisation whose package has no Payroll
calls every payroll endpoint the app uses (manifest ``mobile/src/api/endpoints.manifest.json``:
the endpoints whose view declares a ``payroll.*`` feature) with the app's bearer token → 402
``entitlement.feature_not_in_package`` naming the product (``payroll`` / "Payroll") and the
packages that include it — the body the app's GatedCard shows. A downgrade in the middle of a
signed-in session applies on the very next request with the same token: Payroll's writes answer
402 while its data stays readable (read retention, U-03-T05), and ``GET /o/{org}/entitlements``
(what the app's ``useEntitlement`` reads) keeps only Payroll's ``*.read`` keys.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.urls import resolve

from numo9.catalogue.drf import declared_feature, product_of
from tests.entitlement_helpers import package, subscribe
from tests.me_helpers import self_service_org
from tests.mobile_sweep_helpers import (
    Entry,
    MobileApp,
    can_sign_in,
    employee_records,
    fill,
    manifest,
    stub_id,
)

pytestmark = pytest.mark.django_db

PAYROLL = "payroll"


def feature_of(e: Entry, org: str, ids: dict[str, str]) -> str | None:
    match = resolve(fill(e, org, ids).split("?", 1)[0])
    view = getattr(match.func, "cls", None) or getattr(match.func, "view_class", None)
    return declared_feature(view, e.method) if view is not None else None


@pytest.fixture
def world() -> dict[str, Any]:
    t = self_service_org()
    can_sign_in(t["owner"])
    can_sign_in(t["u_maya"])
    t["app_owner"] = MobileApp(t["owner"], active_org=t["org"])
    t["app_maya"] = MobileApp(t["u_maya"], active_org=t["org"])
    ids = {"pay_stub": stub_id(t), "slip": str(t["issue_maya"].public_id)}
    ids.update(employee_records(t["app_maya"], t))
    t["ids"] = ids
    return t


def payroll_entries(t: dict[str, Any]) -> list[tuple[Entry, str]]:
    org = str(t["org"].public_id)
    found = []
    for e in manifest():
        if e.scope not in ("org", "header") or not e.kinds <= set(t["ids"]):
            continue
        feature = feature_of(e, org, t["ids"])
        if feature and product_of(feature) == PAYROLL:
            found.append((e, feature))
    return found


def app_for(t: dict[str, Any], e: Entry) -> MobileApp:
    app: MobileApp = t["app_maya"] if e.path.startswith("/api/v1/me/employee") else t["app_owner"]
    return app


def never_had_payroll(t: dict[str, Any]) -> None:
    """The organisation's package is Accounting and it never had Payroll (no read retention)."""
    from numo9.entitlements.cache import bump_organisation
    from numo9.entitlements.models import OrgProductHistory
    from numo9.tenancy.context import org_context

    subscribe(t["org"], package("accounting_only", ["accounting"], name="Accounting"))
    with org_context(t["org"]):
        OrgProductHistory.objects.all().delete()
    bump_organisation(str(t["org"].public_id))


def assert_402_payroll(answer: Any, label: str, feature: str, complete: Any) -> None:
    assert answer.status_code == 402, (label, answer.status_code, answer.content[:200])
    data = answer.json()
    assert data["code"] == "entitlement.feature_not_in_package", label
    assert data["product"] == PAYROLL and data["product_name"] == "Payroll", label
    assert data["feature"] == feature, label
    assert {"code": complete.code, "name": "Complete"} in data["packages"], label


def body_for(e: Entry) -> dict[str, Any] | None:
    if e.method == "GET":
        return None
    return e.body or {"start_date": "2026-12-28", "end_date": "2026-12-29"}


def test_org_without_payroll_gets_402_naming_payroll_on_every_payroll_endpoint(
    world: dict[str, Any],
) -> None:
    t, org = world, str(world["org"].public_id)
    entries = payroll_entries(t)
    paths = {e.path for e, _ in entries}
    for expected in (  # the employee's pay, slips, leave and profile screens at least
        "/api/v1/me/employee/pay-stubs/{public_id}",
        "/api/v1/me/employee/slips",
        "/api/v1/me/employee/leave/requests",
        "/api/v1/me/employee/profile",
    ):
        assert expected in paths, expected
    assert len(entries) >= 12 and any(e.method != "GET" for e, _ in entries)

    never_had_payroll(t)
    complete = package("complete", ["accounting", "payroll"], name="Complete")
    for e, feature in entries:
        answer = app_for(t, e).send(e.method, fill(e, org, t["ids"]), body_for(e))
        assert_402_payroll(answer, e.label, feature, complete)
    # Accounting endpoints of the same app keep working (the gate is per product)
    claims = t["app_maya"].send("GET", "/api/v1/me/employee/claims")
    assert claims.status_code == 200, claims.content[:200]


def test_downgrade_mid_session_refuses_payroll_writes_on_the_next_request(
    world: dict[str, Any],
) -> None:
    """Same bearer tokens: the downgrade applies on the very next request. Payroll's data stays
    readable (read retention, U-03-T05) — its writes answer 402, which is what makes the app
    remove the write buttons (mobile src/entitlements)."""
    t, org = world, str(world["org"].public_id)
    entries = payroll_entries(t)
    reads = [(e, f) for e, f in entries if e.method == "GET"]
    writes = [(e, f) for e, f in entries if e.method != "GET"]
    assert reads and writes
    for e, _ in reads:
        answer = app_for(t, e).send("GET", fill(e, org, t["ids"]))
        assert answer.status_code != 402, (e.label, answer.status_code)

    subscribe(t["org"], package("accounting_only", ["accounting"], name="Accounting"))
    complete = package("complete", ["accounting", "payroll"], name="Complete")
    for e, feature in writes:
        answer = app_for(t, e).send(e.method, fill(e, org, t["ids"]), body_for(e))
        assert_402_payroll(answer, e.label, feature, complete)
    for e, _ in reads:
        answer = app_for(t, e).send("GET", fill(e, org, t["ids"]))
        assert answer.status_code != 402, (e.label, answer.status_code)

    data = t["app_owner"].send("GET", f"/api/v1/o/{org}/entitlements").json()
    assert PAYROLL not in data["products"] and PAYROLL in data["read_products"]
    payroll_keys = [f for f in data["features"] if product_of(f) == PAYROLL]
    assert payroll_keys and all(f.endswith(".read") for f in payroll_keys), payroll_keys


def test_entitlements_without_payroll_list_no_payroll_key(world: dict[str, Any]) -> None:
    """What the app's useEntitlement() reads: no Payroll key at all, and the employee's home
    hides the pay and leave sections."""
    t = world
    url = f"/api/v1/o/{t['org'].public_id}/entitlements"
    before = t["app_owner"].send("GET", url).json()
    never_had_payroll(t)
    data = t["app_owner"].send("GET", url).json()
    assert PAYROLL not in data["products"] and PAYROLL not in data["read_products"]
    assert not [f for f in data["features"] if product_of(f) == PAYROLL]
    assert data["version"] != before["version"]
    sections = t["app_maya"].send("GET", "/api/v1/me/employee")
    assert sections.status_code == 402  # the home itself is HR (payroll.hr_core.read)
