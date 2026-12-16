"""Y-03-T03 — employee self-service for the app, ``/api/v1/me/employee/*`` (organisation from the
X-Numo9-Org header): every endpoint returns only the signed-in employee's own records — another
employee's id → 404 on every verb, nothing of theirs in any answer (sweep over every route) — the
SIN is never returned and the bank shows three digits (•••521); slips by year with "Amended" and
the CRA availability date; leave requests list / create / cancel and the working-days preview
without weekends and statutory holidays; claims list / create / edit / submit / resubmit and the
CRA mileage rate; timesheets week / CRUD / submit; a terminated employee reads stubs and slips and
every write answers 403 ``self_service.ended``; another organisation's header → 404."""

from __future__ import annotations

import datetime as dt
import json
import re
from typing import Any

import pytest
from django.test import Client
from django.urls import URLPattern, get_resolver

from numo9.people import lifecycle, pii
from numo9.purchases import expense_claims
from numo9.purchases.models import ExpenseClaim
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.yearend.models import ReportType
from tests.me_helpers import claim_payload, self_service_org

pytestmark = pytest.mark.django_db

BASE = "/api/v1/me/employee"
VERBS = ("get", "post", "put", "patch", "delete")


@pytest.fixture
def t() -> dict[str, Any]:
    t = self_service_org()
    for key in ("maya", "omar"):
        client = Client(HTTP_X_NUMO9_ORG=str(t["org"].public_id))
        client.force_login(t[f"u_{key}"])
        t[f"m_{key}"] = client
    return t


def call(c: Client, method: str, path: str, body: Any = None, **query: Any) -> Any:
    if method == "get":
        return c.get(f"{BASE}{path}", query)
    return getattr(c, method)(f"{BASE}{path}", body or {}, content_type="application/json")


def own_records(t: dict[str, Any], key: str) -> dict[str, str]:
    """One record of each kind for ``key`` (maya / omar): stub, slip, leave request, claim, time."""
    c = t[f"m_{key}"]
    with org_context(t["org"]):
        line = t["run"].lines.get(worker=t[key])
    leave = call(
        c,
        "post",
        "/leave/requests",
        {
            "policy": str(t["vacation"].public_id),
            "start_date": "2026-12-28",
            "end_date": "2026-12-29",
        },
    )
    assert leave.status_code == 201, leave.json()
    claim = call(c, "post", "/claims", claim_payload(t, title=f"Taxi {key}"))
    assert claim.status_code == 201, claim.json()
    entry = call(
        c,
        "post",
        "/timesheets",
        {"project": str(t["project"].public_id), "date": "2026-11-23", "duration": "1:00"},
    )
    assert entry.status_code == 201, entry.json()
    return {
        "stub": str(line.public_id),
        "slip": str(t[f"issue_{key}"].public_id),
        "leave": leave.json()["id"],
        "claim": claim.json()["id"],
        "time": entry.json()["id"],
    }


def mobile_routes() -> list[str]:
    """Every route of numo9.people.mobile_me_urls as written (``me/employee/...``)."""
    module = __import__("numo9.people.mobile_me_urls", fromlist=["urlpatterns"])
    return [str(p.pattern) for p in module.urlpatterns if isinstance(p, URLPattern)]


KIND_OF = {
    "pay-stubs": "stub",
    "slips": "slip",
    "leave/requests": "leave",
    "claims": "claim",
    "timesheets": "time",
}


def kind_of(route: str) -> str:
    for prefix, kind in KIND_OF.items():
        if f"/{prefix}/<uuid:public_id>" in route:
            return kind
    raise AssertionError(route)


def test_every_route_is_mounted_in_the_project() -> None:
    routes = mobile_routes()
    assert len(routes) == 21
    assert all(r.startswith("me/employee") for r in routes)
    for name in ("mobile-me", "mobile-me-claim-resubmit", "mobile-me-profile"):
        assert get_resolver().reverse_dict.get(name), name


@pytest.mark.tenant_isolation
def test_sweep_another_employees_records_are_404_and_never_shown(t: dict[str, Any]) -> None:
    maya, omar = own_records(t, "maya"), own_records(t, "omar")
    c = t["m_omar"]
    secrets = set(maya.values()) | {str(t["maya"].public_id), "Maya Chen"}
    checked = 0
    for route in mobile_routes():
        path = route.removeprefix("me/employee")
        if "<uuid:public_id>" in route:
            kind = kind_of(route)
            foreign = path.replace("<uuid:public_id>", maya[kind])
            for verb in VERBS:
                answer = call(c, verb, foreign)
                assert answer.status_code in (404, 405), (route, verb, answer.status_code)
            own = call(c, "get", path.replace("<uuid:public_id>", omar[kind]))
            mine = [call(c, v, path.replace("<uuid:public_id>", omar[kind])) for v in VERBS]
            assert any(a.status_code != 404 for a in [own, *mine]), route
        else:
            answer = call(c, "get", path)
            if answer.status_code == 405:  # POST only (timesheets/submit): Maya's ids → 404
                refused = call(c, "post", path, {"ids": [maya["time"]]})
                assert refused.status_code == 404, (route, refused.content[:200])
                checked += 1
                continue
            assert answer.status_code != 404, (route, answer.content[:200])
            text = answer.content.decode()
            leaked = [s for s in secrets if s in text]
            assert not leaked, (route, leaked)
        checked += 1
    assert checked == len(mobile_routes())


def test_sin_never_returned_and_bank_three_digits(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        pii.set_sin(t["maya"], "046454286")
        pii.set_bank(t["maya"], "003", "12345", "0004521")
        t["maya"].pay_method = "direct_deposit"
        t["maya"].save()
    profile = call(t["m_maya"], "get", "/profile")
    assert profile.status_code == 200, profile.content[:300]
    body = profile.json()
    assert "sin" not in body
    assert body["direct_deposit"]["account"] == "•••521"
    text = json.dumps(body)
    assert "286" not in text and "0004521" not in text and "4521" not in text
    with org_context(t["org"]):
        line = t["run"].lines.get(worker=t["maya"])
    stub = call(t["m_maya"], "get", f"/pay-stubs/{line.public_id}").json()
    assert stub["deposit"] == "•••521"
    for path in ("", "/pay-stubs", "/slips", f"/slips/{t['issue_maya'].public_id}"):
        text = call(t["m_maya"], "get", path).content.decode()
        assert "046454286" not in text and not re.search(r'"sin"', text), path


def test_slips_by_year_with_amended_and_availability(t: dict[str, Any]) -> None:
    slips = call(t["m_maya"], "get", "/slips").json()
    years = {y["tax_year"]: y for y in slips["years"]}
    assert years[2025]["issued"] is True
    assert years[2025]["available_by"] == "2026-02-28"
    (slip,) = years[2025]["slips"]
    assert slip["amended"] is False and slip["available_by"] == "2026-02-28"
    pay_year = t["run"].pay_date.year
    assert years[pay_year]["available_by"] == dt.date(pay_year + 1, 2, 28).isoformat()
    assert years[pay_year]["issued"] is False and years[pay_year]["slips"] == []
    assert [
        y["tax_year"] for y in call(t["m_maya"], "get", "/slips", year="2025").json()["years"]
    ] == [2025]
    with org_context(t["org"]):
        type(t["issue_maya"])._base_manager.filter(pk=t["issue_maya"].pk).update(
            report_type=ReportType.AMENDED
        )
    detail = call(t["m_maya"], "get", f"/slips/{t['issue_maya'].public_id}").json()
    assert detail["amended"] is True and detail["boxes"]


def test_leave_requests_preview_and_cancel(t: dict[str, Any]) -> None:
    c = t["m_maya"]
    # Fri 25 Dec 2026 (Christmas) to Mon 28 Dec: weekend and the statutory holidays excluded
    preview = call(
        c,
        "get",
        "/leave/preview",
        policy=str(t["vacation"].public_id),
        start_date="2026-12-24",
        end_date="2026-12-29",
    ).json()
    assert "2026-12-25" not in preview["working_dates"]
    assert "2026-12-26" not in preview["working_dates"]  # Saturday (and Boxing Day)
    assert "2026-12-27" not in preview["working_dates"]
    assert preview["holidays"]
    made = call(
        c,
        "post",
        "/leave/requests",
        {
            "policy": str(t["vacation"].public_id),
            "start_date": "2027-01-05",
            "end_date": "2027-01-06",
        },
    )
    assert made.status_code == 201, made.json()
    listed = call(c, "get", "/leave/requests").json()["results"]
    assert [r["id"] for r in listed] == [made.json()["id"]]
    cancelled = call(c, "post", f"/leave/requests/{made.json()['id']}/cancel", {"reason": ""})
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert call(c, "get", "/leave/requests", status="pending").json()["results"] == []


def test_claims_edit_submit_resubmit_and_mileage(t: dict[str, Any]) -> None:
    c = t["m_maya"]
    claim = call(c, "post", "/claims", claim_payload(t)).json()
    edited = call(c, "patch", f"/claims/{claim['id']}", claim_payload(t, title="Kingston trip"))
    assert edited.status_code == 200, edited.json()
    assert edited.json()["title"] == "Kingston trip"
    early = call(c, "post", f"/claims/{claim['id']}/resubmit")
    assert early.status_code == 409 and early.json()["code"] == "self_service.claim_not_rejected"
    submitted = call(c, "post", f"/claims/{claim['id']}/submit")
    assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
    locked = call(c, "patch", f"/claims/{claim['id']}", claim_payload(t))
    assert locked.status_code == 400 and locked.json()["code"] == "purchases.expense.not_editable"
    with org_context(t["org"]):
        row = ExpenseClaim.objects.get(public_id=claim["id"])
        expense_claims.reject(row, t["dana"], "Missing receipt")
    fixed = call(c, "patch", f"/claims/{claim['id']}", claim_payload(t, title="With receipt"))
    assert fixed.status_code == 200, fixed.json()
    again = call(c, "post", f"/claims/{claim['id']}/resubmit")
    assert again.status_code == 200, again.json()
    assert again.json()["status"] == "submitted"
    rate = call(c, "get", "/claims/mileage-rate", date="2026-06-15")
    assert rate.status_code == 200, rate.json()
    body = rate.json()
    assert body["region"] == "provinces" and body["tier_threshold_km"] == 5000
    assert body["first_tier_rate"] and body["year_to_date_km"] == "0"


def test_timesheets_week_crud_submit(t: dict[str, Any]) -> None:
    c = t["m_maya"]
    entry = call(
        c,
        "post",
        "/timesheets",
        {"project": str(t["project"].public_id), "date": "2026-11-24", "duration": "2:00"},
    ).json()
    week = call(c, "get", "/timesheets", **{"from": "2026-11-23", "to": "2026-11-29"}).json()
    assert week["minutes"] == 120 and [e["id"] for e in week["results"]] == [entry["id"]]
    assert (
        call(c, "patch", f"/timesheets/{entry['id']}", {"duration": "3"}).json()["minutes"] == 180
    )
    second = call(
        c,
        "post",
        "/timesheets",
        {"project": str(t["project"].public_id), "date": "2026-11-25", "duration": "1:00"},
    ).json()
    assert call(c, "delete", f"/timesheets/{second['id']}").status_code == 204
    submitted = call(
        c, "post", "/timesheets/submit", {"date_from": "2026-11-23", "date_to": "2026-11-29"}
    )
    assert submitted.status_code == 200 and submitted.json()["submitted"] == 1


def test_terminated_employee_is_read_only(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        lifecycle.transition(t["maya"], "terminate", day=dt.date.today() - dt.timedelta(days=10))
    c = t["m_maya"]
    assert call(c, "get", "/pay-stubs").status_code == 200
    assert call(c, "get", "/slips").status_code == 200
    assert call(c, "get", "").json()["access"] == "read_only"
    for method, path, body in (
        ("post", "/claims", claim_payload(t)),
        ("post", "/leave/requests", {"policy": str(t["vacation"].public_id)}),
        ("post", "/timesheets", {"project": str(t["project"].public_id)}),
        ("patch", "/profile", {"phone": "416-555-0100"}),
    ):
        refused = call(c, method, path, body)
        assert refused.status_code == 403, (path, refused.content[:200])
        assert refused.json()["code"] == "self_service.ended", path


@pytest.mark.tenant_isolation
def test_the_organisation_comes_from_the_header(t: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Elsewhere Ltd.")
    c = Client(HTTP_X_NUMO9_ORG=str(other.public_id))
    c.force_login(t["u_maya"])
    assert c.get(f"{BASE}/pay-stubs").status_code == 404
    bare = Client()
    bare.force_login(t["u_maya"])
    assert bare.get(f"{BASE}/pay-stubs").status_code == 404


def test_openapi_documents_every_mobile_route(t: dict[str, Any]) -> None:
    schema = t["m_maya"].get("/api/schema/", {"format": "json"}).json()
    paths = schema["paths"]
    for route in mobile_routes():
        documented = "/api/v1/" + route.replace("<uuid:public_id>", "{public_id}")
        assert documented in paths, documented
        for operation in paths[documented].values():
            assert operation["operationId"].startswith("mobile_me_")
            assert any(p["name"] == "X-Numo9-Org" for p in operation["parameters"])
