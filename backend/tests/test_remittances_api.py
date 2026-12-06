"""N-07-T12 — APIs ``/payroll/remittances/`` (feature ``payroll.core``; permissions
``payroll.remittances.view`` / ``.manage`` / ``.pay``).

Acceptance: sweep (tenant sweep of the four routes clean). Also: the list with the profile, the
remittances, the calendar of periods (incl. periods without a remittance) and the explicit pay
state; the empty state without a profile; the detail with the PD7A summary, bank accounts and
payments; recording a payment (201, then 200 created false for the same reference, 400 codes);
setting and changing the remitter type (201, 400 start boundary); 402 without the Payroll
product; 403 without the permission; another organisation's remittance 404; OpenAPI.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.accounts.models import User
from numo9.payroll.posting import post
from numo9.remittances.aggregation import refresh
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile, rp_account

pytestmark = pytest.mark.django_db
REASON = "Paid from the line of credit attached to chequing"


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2027-01-12 17:00:00", tick=True):
        yield


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    profile(org, "regular")
    post(approved_run(org, team), team["dana"])
    remittance = refresh(org, PAY_DATE)
    assert remittance is not None
    base = f"/api/v1/o/{org.public_id}/payroll/remittances/"
    return {"org": org, "rem": remittance, "base": base, "bank": chequing(org), **team}


def test_list_with_profile_calendar_and_pay_state(ctx: dict[str, Any]) -> None:
    response = browser(ctx["dana"]).get(ctx["base"], {"from": "2026-11-01", "to": "2027-02-28"})
    assert response.status_code == 200
    body = response.json()
    assert body["today"] == "2027-01-12"
    assert body["profile"]["remitter_type"] == "regular"
    assert body["profile"]["registration"]["number"] == "123456782 RP 0001"
    [row] = body["remittances"]
    assert {k: row[k] for k in ("period_start", "due_date", "status", "amount", "balance")} == {
        "period_start": "2026-12-01",
        "due_date": "2027-01-15",
        "status": "due",
        "amount": "1541.90",
        "balance": "1541.90",
    }
    assert [(p["start"], p["due_date"], p["rolled"], p["status"]) for p in body["calendar"]] == [
        ("2026-11-01", "2026-12-15", False, None),
        ("2026-12-01", "2027-01-15", False, "due"),
        ("2027-01-01", "2027-02-15", False, None),
        ("2027-02-01", "2027-03-15", False, None),
    ]
    assert body["pay"] == {
        "available": False,
        "available_after": "G-09",
        "reason": "Pay from Numo9 — available in Tax payments.",
        "help": "Until then, pay in your bank or CRA My Business Account and record the payment "
        "here.",
    }
    assert body["can"] == {"record_payment": True, "manage": True} and body["empty_message"] == ""
    assert browser(ctx["dana"]).get(ctx["base"], {"status": "paid"}).json()["remittances"] == []
    assert browser(ctx["dana"]).get(ctx["base"], {"status": "late"}).status_code == 400
    assert browser(ctx["dana"]).get(ctx["base"], {"year": "2026"}).json()["remittances"]
    assert (
        browser(ctx["dana"])
        .get(ctx["base"], {"from": "2027-02-01", "to": "2027-01-01"})
        .status_code
        == 400
    )


def test_empty_state_without_a_profile() -> None:
    org = chart_org("Birch Ltd.")
    owner = User.objects.create_user("owner@birch.ca", name="Birch owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    body = browser(owner).get(f"/api/v1/o/{org.public_id}/payroll/remittances/").json()
    assert body["profile"] is None and body["calendar"] == [] and body["remittances"] == []
    assert body["empty_message"] == "Set your remitter type to see remittance due dates."


def test_detail_and_record_payment(ctx: dict[str, Any]) -> None:
    url = f"{ctx['base']}{ctx['rem'].public_id}"
    body = browser(ctx["dana"]).get(url).json()
    assert body["amount"] == "1541.90" and body["components"][0]["total"] == "573.08"
    assert body["pay"]["available"] is False and body["payments"] == []
    assert body["bank_accounts"] == [
        {"id": str(ctx["bank"].public_id), "name": "RBC Chequing", "code": "1010"}
    ]
    payload = {
        "reference": "RBC-2027-0112",
        "paid_on": "2027-01-12",
        "bank_account": str(ctx["bank"].public_id),
        "override_reason": REASON,
    }
    made = browser(ctx["omar"]).post(f"{url}/payments", payload, "application/json")
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["created"] is True and body["status"] == "paid" and body["balance"] == "0.00"
    assert body["payment"]["method"] == "manual" and body["payment"]["recorded_by"] == "Omar Haddad"
    assert body["payment"]["journal"]["number"]
    assert [p["confirmation"] for p in body["payments"]] == ["RBC-2027-0112"]
    again = browser(ctx["omar"]).post(f"{url}/payments", payload, "application/json")
    assert again.status_code == 200 and again.json()["created"] is False
    future = browser(ctx["omar"]).post(
        f"{url}/payments",
        {**payload, "reference": "X", "paid_on": "2027-01-20"},
        "application/json",
    )
    assert future.status_code == 400
    assert future.json()["paid_on"] == [
        "Record a payment once it is made: 2027-01-20 is in the future."
    ]


def test_payment_refusals_are_400_with_codes(ctx: dict[str, Any]) -> None:
    url = f"{ctx['base']}{ctx['rem'].public_id}/payments"
    missing = browser(ctx["omar"]).post(
        url,
        {"reference": "", "paid_on": "2027-01-12", "bank_account": str(ctx["bank"].public_id)},
        "application/json",
    )
    assert missing.status_code == 400 and "confirmation" in missing.json()


def test_profiles_get_and_change(ctx: dict[str, Any]) -> None:
    url = f"{ctx['base']}profiles"
    body = browser(ctx["dana"]).get(url).json()
    assert body["current"]["remitter_type"] == "regular"
    assert [a["number"] for a in body["rp_accounts"]] == ["123456782 RP 0001"]
    assert [t["value"] for t in body["remitter_types"]] == [
        "regular",
        "quarterly",
        "accelerated_1",
        "accelerated_2",
    ]
    changed = browser(ctx["omar"]).post(
        url, {"remitter_type": "accelerated_1", "effective_from": "2027-01-16"}, "application/json"
    )
    assert changed.status_code == 201, changed.content
    profiles = changed.json()["profiles"]
    assert [(p["remitter_type"], p["effective_from"], p["effective_to"]) for p in profiles] == [
        ("accelerated_1", "2027-01-16", None),
        ("regular", "2026-01-01", "2027-01-15"),
    ]
    boundary = browser(ctx["omar"]).post(
        url, {"remitter_type": "quarterly", "effective_from": "2027-05-01"}, "application/json"
    )
    assert boundary.status_code == 400 and "effective_from" in boundary.json()


def test_402_without_the_payroll_product(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    client = browser(ctx["omar"])
    read = client.get(ctx["base"])
    assert read.status_code == 402 and read.json()["feature"] == "payroll.core.read"
    write = client.post(f"{ctx['base']}profiles", {}, "application/json")
    assert write.status_code == 402 and write.json()["feature"] == "payroll.core.write"


def test_403_without_the_permission(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("clerk@mapleandpine.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    assert browser(clerk).get(ctx["base"]).status_code == 403
    hr = User.objects.create_user("hr@mapleandpine.ca", name="HR person")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    url = f"{ctx['base']}{ctx['rem'].public_id}/payments"
    assert browser(hr).post(url, {}, "application/json").status_code == 403


def test_another_organisations_remittance_is_not_found(ctx: dict[str, Any]) -> None:
    other = chart_org("Other Ltd.")
    rp_account(other)
    stranger = User.objects.create_user("owner@other.ca", name="Other owner")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="owner")
    url = f"/api/v1/o/{other.public_id}/payroll/remittances/{ctx['rem'].public_id}"
    assert browser(stranger).get(url).status_code == 404


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.remittances_sweep_urls")
    assert len(results) == 4
    assert [r.problems for r in results if not r.ok] == []


def test_openapi_documents_the_routes(ctx: dict[str, Any]) -> None:
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    base = "/api/v1/o/{org}/payroll/remittances/"
    for route in ("", "profiles", "{public_id}", "{public_id}/payments"):
        assert f"{base}{route}" in paths
