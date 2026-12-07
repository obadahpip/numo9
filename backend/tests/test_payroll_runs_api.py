"""N-02-T18 — the pay-run endpoints wizard steps 4–5 need: summary, approve, post (feature
``payroll.core``; permissions ``payroll.runs.view`` / ``.approve`` / ``.post``).

Also: the limit indicator and result links in the summary, approve over the limit (403 with the
next approvers, run routed), the preparer refused, the typed confirmation, posting once (a
repeated request answers created: false), the Payroll lock date, 402 without the Payroll product,
403 without the permission, the tenant sweep and the OpenAPI document.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.orgsettings.models import LockDate
from numo9.payroll.approvals import submit_for_approval
from numo9.payroll.models import PayRunStatus
from numo9.payroll.runs import calculate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team, priced_run

pytestmark = pytest.mark.django_db


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    pay_run = approved_run(org, team)
    base = f"/api/v1/o/{org.public_id}/payroll/runs/{pay_run.public_id}"
    return {"org": org, "run": pay_run, "base": base, **team}


def test_summary_for_the_post_step(ctx: dict[str, Any]) -> None:
    body = browser(ctx["dana"]).get(ctx["base"]).json()
    assert body["number"] == "2026-01" and body["status"] == "approved"
    assert body["status_label"] == "Approved" and body["confirmation"] == "2026-01"
    assert (body["period_start"], body["period_end"], body["pay_date"]) == (
        "2026-11-22",
        "2026-12-05",
        PAY_DATE.isoformat(),
    )
    assert body["employees"] == 2
    assert body["totals"] == {
        "gross": "6173.07",
        "benefits": "0.00",
        "employee_deductions": "1136.00",
        "employer_contributions": "405.90",
        "net": "5037.07",
        "approval_amount": "6578.97",
        "cash_needed": "6578.97",
    }
    assert body["approval"]["is_preparer"] and body["approval"]["limit"] == "30000.00"
    assert [s["action"] for s in body["history"]] == ["submitted", "approved"]
    assert body["approved_by"] == "Omar Haddad" and body["journal"] is None
    assert body["allowed_actions"] == ["post", "send_back"]
    assert body["can"] == {"approve": True, "post": True, "prepare": True, "eft": True}
    assert body["links"] == [
        {"key": "journal", "available": False, "available_after": None, "href": None},
        {"key": "register", "available": False, "available_after": None, "href": None},
        {"key": "eft", "available": False, "available_after": None, "href": None},
        {"key": "stubs", "available": False, "available_after": None, "href": None},
    ]


def test_post_needs_the_typed_confirmation_then_posts_once(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    wrong = client.post(f"{ctx['base']}/post", {"confirmation": "2026-1"}, "application/json")
    assert wrong.status_code == 400 and wrong.json()["code"] == "payroll.run.confirmation"
    posted = client.post(f"{ctx['base']}/post", {"confirmation": "2026-01"}, "application/json")
    assert posted.status_code == 200, posted.content
    body = posted.json()
    assert body["created"] and body["status"] == "posted" and body["journal"]["number"]
    journal_link = body["links"][0]
    assert journal_link["available"] and journal_link["href"] == (
        f"/o/{ctx['org'].public_id}/accounting/journals/{body['journal']['id']}"
    )
    assert body["links"][2] == {
        "key": "eft",
        "available": True,
        "available_after": None,
        "href": f"/o/{ctx['org'].public_id}/payroll/runs/{ctx['run'].public_id}#eft-file",
    }
    assert body["allowed_actions"] == ["mark_paid", "reverse"]
    again = client.post(f"{ctx['base']}/post", {"confirmation": "2026-01"}, "application/json")
    assert again.status_code == 200 and again.json()["created"] is False
    assert again.json()["journal"] == body["journal"]
    other_key = client.post(
        f"{ctx['base']}/post",
        {"confirmation": "2026-01", "idempotency_key": "tab-2"},
        "application/json",
    )
    assert other_key.status_code == 409 and other_key.json()["code"] == "payroll.run.already_posted"


def test_post_refused_by_the_payroll_lock_date(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        LockDate(organisation=ctx["org"], module="payroll", level="everyone", date=PAY_DATE).save()
    response = browser(ctx["dana"]).post(
        f"{ctx['base']}/post", {"confirmation": "2026-01"}, "application/json"
    )
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "lock.violation" and "Payroll lock date is 2026-12-11" in body["detail"]


def test_approve_over_the_limit_routes_the_run(ctx: dict[str, Any]) -> None:
    pay_run = priced_run(ctx["org"], "22940.00", "1910.12", created_by=ctx["dana"])
    submit_for_approval(calculate(pay_run, ctx["dana"]), ctx["dana"])
    url = f"/api/v1/o/{ctx['org'].public_id}/payroll/runs/{pay_run.public_id}"
    summary = browser(ctx["sam"]).get(url).json()["approval"]
    assert summary["within_limit"] is False and summary["limit"] == "20000.00"
    assert [a["name"] for a in summary["next_approvers"]] == ["Omar Haddad"]
    refused = browser(ctx["sam"]).post(f"{url}/approve")
    assert refused.status_code == 403
    body = refused.json()
    assert body["code"] == "approval.limit_exceeded" and body["routed"] is True
    assert body["limit"] == "20000.00" and body["amount"] == "24850.12"
    assert [a["name"] for a in body["approvers"]] == ["Omar Haddad"]
    assert "Omar Haddad" in body["detail"]
    preparer = browser(ctx["dana"]).post(f"{url}/approve")
    assert preparer.status_code == 403 and preparer.json()["code"] == "approval.self_approval"
    approved = browser(ctx["omar"]).post(f"{url}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == PayRunStatus.APPROVED
    history = [s["action"] for s in approved.json()["history"]]
    assert history == ["submitted", "routed", "approved"]
    again = browser(ctx["omar"]).post(f"{url}/approve")
    assert again.status_code == 409 and again.json()["code"] == "payroll.run.illegal_transition"


def test_402_without_the_payroll_product(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    client = browser(ctx["omar"])
    read = client.get(ctx["base"])
    assert read.status_code == 402 and read.json()["feature"] == "payroll.core.read"
    write = client.post(f"{ctx['base']}/post", {"confirmation": "2026-01"}, "application/json")
    assert write.status_code == 402 and write.json()["feature"] == "payroll.core.write"


def test_403_without_the_permission(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("clerk@mapleandpine.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    client = browser(clerk)
    assert client.get(ctx["base"]).status_code == 403
    assert client.post(f"{ctx['base']}/approve").status_code == 403
    hr = User.objects.create_user("hr@mapleandpine.ca", name="HR person")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    assert browser(hr).post(f"{ctx['base']}/post", {}, "application/json").status_code == 403


def test_another_organisations_run_is_not_found(ctx: dict[str, Any]) -> None:
    other = chart_org("Other Ltd.")
    stranger = User.objects.create_user("owner@other.ca", name="Other owner")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="owner")
    url = f"/api/v1/o/{other.public_id}/payroll/runs/{ctx['run'].public_id}"
    assert browser(stranger).get(url).status_code == 404


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.payroll_sweep_urls")
    # constants (N-01) + 4 schedule routes and 12 run routes (N-02-T13 / T16; 3 of them T18)
    # + 8 pay item routes (N-03-T12) + the line explanation (N-04-T24) + 6 stub / re-issue /
    # tie-out / register routes (N-05-T08, T10) + the practice payroll access (N-10-T02) + the
    # practice overview (N-10-T05, exempt: /api/v1/practice/).
    assert len(results) == 34
    assert [r.problems for r in results if not r.ok] == []


def test_openapi_documents_the_routes(ctx: dict[str, Any]) -> None:
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ("", "/approve", "/post"):
        assert f"/api/v1/o/{{org}}/payroll/runs/{{public_id}}{route}" in paths
