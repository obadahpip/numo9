"""M-01-T10 — REST API /api/v1/o/<org>/people/workers: CRUD, status actions, reveal, filters;
feature key payroll.hr_core (the plan's hr.core).

Acceptance: OpenAPI documented; tenant sweep registered (another organisation's worker is a 404 on
every verb of every route); 402 when the product is absent. Also: create with SIN and bank (never
returned — no response but a reveal contains them), validation errors per field, list filters
(q, status, type, province, archived), ordering, paging, tab counts, profile with history and
allowed actions, patch incl. a province move, status actions incl. an illegal one, archive,
permissions (HR edits, Payroll only views, employee nothing).
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.people.models import Worker
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.people_helpers import SIN_A, SIN_B, worker

pytestmark = pytest.mark.django_db

SECRETS = (SIN_A, SIN_B, "046 454 286", "0004521", "12345")


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    return {
        "org": org,
        "client": browser(who["owner"]),
        "base": f"/api/v1/o/{org.public_id}/people/workers",
        **who,
    }


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        response = client.get(url, query)
    else:
        response = getattr(client, method)(url, data or {}, content_type="application/json")
    if response.content:
        text = response.content.decode()
        if not url.endswith(("reveal-sin", "reveal-bank")):
            for secret in SECRETS:
                assert secret not in text, (url, secret)
    return response


MAYA = {
    "legal_first_name": "Maya",
    "legal_last_name": "Chen",
    "email": "maya.chen@mapleandpine.ca",
    "province_of_employment": "ON",
    "hire_date": "2026-01-05",
    "sin": "046 454 286",
    "bank": {"institution": "003", "transit": "12345", "account": "0004521"},
    "postal_code": "m5h3t4",
    "province": "ON",
}


def create(ctx: dict[str, Any], **body: Any) -> dict[str, Any]:
    response = call(ctx["client"], "post", ctx["base"], {**MAYA, **body})
    assert response.status_code == 201, response.content
    created: dict[str, Any] = response.json()
    return created


def test_create_and_get_never_return_secrets(ctx: dict[str, Any]) -> None:
    body = create(ctx)
    assert body["status"] == "draft" and body["employee_number"] == "E-0001"
    assert body["sin"] == {"masked": "*** *** 286", "has_value": True, "temporary": False}
    assert body["bank"] == {"masked": "•••• 4521", "has_value": True}
    assert body["pay_method"] == "direct_deposit"  # bank details given
    assert body["postal_code"] == "M5H 3T4"
    assert body["province_history"] == [
        {"province": "ON", "effective_from": "2026-01-05", "effective_to": None}
    ]
    assert body["allowed_actions"] == ["activate"]
    got = call(ctx["client"], "get", f"{ctx['base']}/{body['id']}").json()
    assert got["sin"]["masked"] == "*** *** 286" and "sin" not in json.dumps(got["bank"])


def test_validation_errors(ctx: dict[str, Any]) -> None:
    response = call(
        ctx["client"],
        "post",
        ctx["base"],
        {**MAYA, "sin": "046 454 287", "hire_date": "2026-02-01", "termination_date": "2026-01-01"},
    )
    assert response.status_code == 400
    errors = response.json()
    assert "check-digit" in json.dumps(errors["sin"])
    assert "termination_date" in errors
    missing = call(ctx["client"], "post", ctx["base"], {"legal_first_name": "X"}).json()
    assert {"legal_last_name", "province_of_employment", "hire_date"} <= set(missing)


def test_list_filters_ordering_paging(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    worker(org, legal_first_name="Maya", legal_last_name="Chen", status="active")
    worker(org, legal_first_name="Julien", legal_last_name="Tremblay", province_of_employment="QC")
    worker(
        org,
        legal_first_name="Grace",
        legal_last_name="Okafor",
        preferred_name="Gigi",
        type="contractor",
        province_of_employment="BC",
        hire_date=dt.date(2025, 6, 1),
    )
    gone = worker(org, legal_first_name="Ewan", legal_last_name="MacDonald")
    with org_context(org):
        gone.soft_delete()

    def names(**query: Any) -> list[str]:
        data = call(ctx["client"], "get", ctx["base"], **query).json()
        return [r["display_name"] for r in data["results"]]

    assert names() == ["Maya Chen", "Gigi Okafor", "Julien Tremblay"]
    assert names(q="gigi") == ["Gigi Okafor"] and names(q="E-0002") == ["Julien Tremblay"]
    assert names(status="active") == ["Maya Chen"]
    assert names(status="draft,active", type="employee") == ["Maya Chen", "Julien Tremblay"]
    assert names(province="qc") == ["Julien Tremblay"]
    assert names(archived="true") == ["Ewan MacDonald"]
    assert names(ordering="-name") == ["Julien Tremblay", "Gigi Okafor", "Maya Chen"]
    assert names(ordering="hire_date")[0] == "Gigi Okafor"
    page = call(ctx["client"], "get", ctx["base"], limit=2).json()
    assert page["count"] == 3 and page["next_offset"] == 2 and len(page["results"]) == 2
    assert page["counts"] == {"employee": 2, "contractor": 1}
    assert page["results"][0]["sin"] == {"masked": "", "has_value": False}


def test_patch_move_and_status_actions(ctx: dict[str, Any]) -> None:
    body = create(ctx)
    url = f"{ctx['base']}/{body['id']}"
    changed = call(ctx["client"], "patch", url, {"city": "Toronto", "sin": SIN_B}).json()
    assert changed["city"] == "Toronto" and changed["sin"]["masked"] == "*** *** 544"
    moved = call(
        ctx["client"],
        "patch",
        url,
        {"province_of_employment": "QC", "province_effective_from": "2026-07-01"},
    ).json()
    assert [r["province"] for r in moved["province_history"]] == ["ON", "QC"]
    refused = call(ctx["client"], "patch", url, {"status": "active"})
    assert refused.status_code == 400 and "action" in refused.json()["status"][0]
    active = call(ctx["client"], "post", f"{url}/status", {"action": "activate"}).json()
    assert active["status"] == "active" and active["allowed_actions"] == [
        "start_leave",
        "terminate",
    ]
    bad = call(ctx["client"], "post", f"{url}/status", {"action": "rehire", "day": "2026-09-01"})
    assert bad.status_code == 400 and "status" in bad.json()
    ended = call(
        ctx["client"],
        "post",
        f"{url}/status",
        {"action": "terminate", "day": "2026-06-30", "reason": "Resigned"},
    ).json()
    assert ended["status"] == "terminated" and ended["termination_date"] == "2026-06-30"
    assert ended["employment_periods"][0]["termination_reason"] == "Resigned"
    assert call(ctx["client"], "delete", url).status_code == 204
    assert call(ctx["client"], "get", url).status_code == 404
    with org_context(ctx["org"]):
        assert Worker.objects.filter(public_id=body["id"]).exists()  # archived, not deleted


def test_permissions(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    body = create(ctx)
    roles = {}
    for role in ("hr", "payroll", "employee"):
        user = User.objects.create_user(f"{role}@mapleandpine.ca", name=role)
        OrganisationMember.objects.create(organisation=org, user=user, role=role)
        roles[role] = browser(user)
    url = f"{ctx['base']}/{body['id']}"
    assert call(roles["hr"], "patch", url, {"city": "Ottawa"}).status_code == 200
    assert call(roles["payroll"], "get", url).status_code == 200
    assert call(roles["payroll"], "patch", url, {"city": "Hull"}).status_code == 403
    assert call(roles["employee"], "get", ctx["base"]).status_code == 403


def test_402_without_the_payroll_product(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    response = call(ctx["client"], "get", ctx["base"])
    assert response.status_code == 402
    data = response.json()
    assert data["code"] == "entitlement.feature_not_in_package"
    assert data["feature"] == "payroll.hr_core.read" and data["product"] == "payroll"


def test_openapi_documents_the_routes(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ("", "/{public_id}", "/{public_id}/status", "/{public_id}/reveal-sin"):
        assert f"/api/v1/o/{{org}}/people/workers{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.people_sweep_urls")
    # 7 worker (M-01) + 8 structure (M-02) + 9 classification (N-11-T08) + 12 onboarding (M-04-T10)
    # + self-service access (M-06-T11) + profile changes, decision, self-service settings (M-06-T05)
    assert len(results) == 40
    assert [r.problems for r in results if not r.ok] == []
