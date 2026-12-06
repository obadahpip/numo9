"""M-03-T10 — leave APIs /api/v1/o/<org>/leave/policies, /requests, /balances, /calendar
(feature payroll.hr_leave — the plan's "hr.leave").

Acceptance: OpenAPI documented; tenant sweep (another organisation's policy, request or entry is
a 404 on every verb of every leave route). Also: policies CRUD with model codes; requests filed
and submitted (routing), filters, detail with the holidays not counted; status actions; the
live preview (Victoria Day counted out, ok / fix verdicts); decisions — manager, HR, self-approval
403, not-the-approver 403, reject needs a reason; bulk approve of 10 requests in one call with a
per-request refusal; the inbox with flags; balances with entitlement and next step; the ledger
statement; manual adjustment (reason required, audited); the calendar with holidays;
permissions; 402 without Payroll.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.leave import ledger
from numo9.leave.models import EntryKind, LeaveEntry, LeaveRequest
from numo9.people.assignments import assign
from numo9.rbac.models import Role, RolePermission
from numo9.rbac.system_roles import sync_system_roles
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.leave_helpers import employee, policy
from tests.people_helpers import department, link_matching, position

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date


def member(org: Organisation, role: str, email: str, name: str) -> User:
    user = User.objects.create_user(email=email, password="x" * 12, name=name)
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user


def client_for(user: User) -> Client:
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture
def t() -> dict[str, Any]:
    sync_system_roles(Role, RolePermission)  # the reused test DB gets the new leave permissions
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    users = {
        "dana": member(org, "owner", "dana@mapleandpine.ca", "Dana Owen"),
        "priya": member(org, "hr", "priya@mapleandpine.ca", "Priya Singh"),
        "omar": member(org, "employee", "omar@mapleandpine.ca", "Omar Haddad"),
        "maya": member(org, "employee", "maya.chen@mapleandpine.ca", "Maya Chen"),
        "sam": member(org, "employee", "sam@mapleandpine.ca", "Sam Patel"),
        "pay": member(org, "payroll", "pay@mapleandpine.ca", "Pat Roy"),
    }
    maya = employee(org, hire_date=d(2021, 9, 1))
    omar = employee(
        org,
        hire_date=d(2018, 1, 8),
        legal_first_name="Omar",
        legal_last_name="Haddad",
        email="omar@mapleandpine.ca",
    )
    lee = employee(
        org,
        hire_date=d(2022, 3, 1),
        legal_first_name="Lee",
        legal_last_name="Wong",
        email="lee@mapleandpine.ca",
    )
    link_matching(org, (maya, omar, lee), users.values())  # self-service links (M-06)
    ops = department(org, "OPS", "Operations")
    clerk = position(org, "Warehouse clerk", ops)
    with org_context(org):
        assign(maya, clerk, omar, d(2026, 1, 1))
        assign(lee, clerk, omar, d(2026, 1, 1))
    p = policy(org)
    strict = policy(
        org,
        name="Personal days",
        leave_type="personal",
        jurisdiction="",
        follows_rule=False,
        accrual_method="annual_grant",
        annual_days=D("3"),
    )
    with org_context(org):
        for w in (maya, omar, lee):
            ledger.post(w, p, EntryKind.ACCRUAL, effective_date=d(2026, 1, 31), days=D("10"))
    return {
        "org": org,
        "base": f"/api/v1/o/{org.public_id}/leave",
        "policy": p,
        "strict": strict,
        "ops": ops,
        "w_maya": maya,
        "w_omar": omar,
        "w_lee": lee,
        **users,
        **{f"c_{k}": client_for(u) for k, u in users.items()},
    }


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def file(t: dict[str, Any], worker: str, start: dt.date, end: dt.date, **extra: Any) -> Any:
    body = {
        "worker": str(t[worker].public_id),
        "policy": str(t["policy"].public_id),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "submit": True,
        **extra,
    }
    return call(t["c_dana"], "post", f"{t['base']}/requests", body)  # the owner files


def test_policies(t: dict[str, Any]) -> None:
    c, base = t["c_priya"], t["base"]
    made = call(
        c,
        "post",
        f"{base}/policies",
        {
            "name": "Sick days (Ontario)",
            "leave_type": "sick",
            "accrual_method": "annual_grant",
            "jurisdiction": "ON",
            "follows_rule": True,
        },
    )
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["leave_type"] == "sick" and body["hours_per_day"] == "7.5" and body["has_balance"]
    dup = call(c, "post", f"{base}/policies", {"name": "sick days (ontario)", "leave_type": "sick"})
    assert dup.status_code == 400
    bad = call(
        c,
        "post",
        f"{base}/policies",
        {"name": "Odd", "leave_type": "vacation", "follows_rule": True, "jurisdiction": ""},
    )
    assert bad.status_code == 400
    changed = call(
        c,
        "patch",
        f"{base}/policies/{body['id']}",
        {"allow_negative": True, "negative_limit_days": "2"},
    )
    assert changed.json()["negative_limit_days"] == "2"
    # N-13-T08: the vacation pay mode is chosen on the policy
    vac = call(c, "patch", f"{base}/policies/{t['policy'].public_id}", {"vacation_pay_mode": "x"})
    assert vac.status_code == 400
    vac = call(
        c,
        "patch",
        f"{base}/policies/{t['policy'].public_id}",
        {"vacation_pay_mode": "each_period"},
    )
    assert vac.status_code == 200 and vac.json()["vacation_pay_mode"] == "each_period"
    names = [p["name"] for p in call(c, "get", f"{base}/policies").json()["results"]]
    assert "Sick days (Ontario)" in names
    assert call(c, "delete", f"{base}/policies/{body['id']}").status_code == 204
    assert call(c, "patch", f"{base}/policies/{body['id']}", {"active": False}).status_code == 404
    archived = call(c, "get", f"{base}/policies", archived="true").json()["results"]
    assert [p["archived"] for p in archived if p["id"] == body["id"]] == [True]


def test_file_submit_filter_and_detail(t: dict[str, Any]) -> None:
    made = file(t, "w_maya", d(2026, 5, 18), d(2026, 5, 22), note="Long weekend")
    assert made.status_code == 201, made.content
    r = made.json()
    assert (r["status"], r["days"], r["hours_total"], r["routed_to"]) == (
        "submitted",
        "4",
        "30",
        "manager",
    )
    # the owner filed it: never their decision (no self-approval); HR may step in
    assert r["approver"] == "Omar Haddad" and r["can_decide"] is False
    detail_hr = call(t["c_priya"], "get", f"{t['base']}/requests/{r['id']}").json()
    assert detail_hr["can_decide"] is True
    detail = call(t["c_priya"], "get", f"{t['base']}/requests/{r['id']}").json()
    assert detail["holidays"] == [
        {
            "date": "2026-05-18",
            "name": "Victoria Day",
            "name_fr": detail["holidays"][0]["name_fr"],
            "observed": False,
            "jurisdiction": "ON",
        }
    ]
    file(t, "w_lee", d(2026, 8, 10), d(2026, 8, 11), submit=False)
    base, c = t["base"], t["c_pay"]  # the Payroll role reads leave
    assert call(c, "get", f"{base}/requests", status="submitted").json()["count"] == 1
    assert call(c, "get", f"{base}/requests", worker=str(t["w_lee"].public_id)).json()["count"] == 1
    window = call(c, "get", f"{base}/requests", **{"from": "2026-05-20", "to": "2026-05-20"})
    assert [x["id"] for x in window.json()["results"]] == [r["id"]]
    dept = call(c, "get", f"{base}/requests", department=str(t["ops"].public_id)).json()
    assert dept["count"] == 2
    over = file(t, "w_maya", d(2026, 5, 20), d(2026, 5, 21))
    assert over.status_code == 400 and over.json()["start_date"][0]
    cancelled = call(
        t["c_dana"],
        "post",
        f"{base}/requests/{r['id']}/status",
        {"action": "cancel", "reason": "Plans changed"},
    )
    assert cancelled.json()["status"] == "cancelled"


def test_preview(t: dict[str, Any]) -> None:
    base, c = t["base"], t["c_priya"]
    q = {
        "worker": str(t["w_maya"].public_id),
        "policy": str(t["policy"].public_id),
        "start_date": "2026-05-18",
        "end_date": "2026-05-22",
    }
    seen = call(c, "get", f"{base}/requests/preview", **q).json()
    assert (seen["requested"], seen["requested_hours"], seen["available"], seen["after"]) == (
        "4",
        "30",
        "10",
        "6",
    )
    assert seen["verdict"] == "ok" and seen["calendar_days"] == 5 and seen["weekend_days"] == 0
    assert [h["name"] for h in seen["holidays"]] == ["Victoria Day"]
    assert seen["approver"] == {"kind": "manager", "name": "Omar Haddad"}
    long = call(c, "get", f"{base}/requests/preview", **{**q, "end_date": "2026-06-05"}).json()
    assert (long["requested"], long["after"], long["verdict"], long["code"]) == (
        "14",
        "-4",
        "fix",
        "leave.request.balance",
    )
    bad = call(c, "get", f"{base}/requests/preview", **{**q, "end_date": "2026-05-01"})
    assert bad.status_code == 400
    missing = call(
        c,
        "get",
        f"{base}/requests/preview",
        **{**q, "start_date": "2030-05-20", "end_date": "2030-05-24"},
    )
    assert missing.status_code == 400 and "start_date" in missing.json()


def test_decisions(t: dict[str, Any]) -> None:
    base = t["base"]
    r = file(t, "w_maya", d(2026, 7, 13), d(2026, 7, 15)).json()
    own = call(t["c_maya"], "post", f"{base}/requests/{r['id']}/decision", {"decision": "approve"})
    assert own.status_code == 403 and own.json()["code"] == "approval.self_approval"
    other = call(t["c_sam"], "post", f"{base}/requests/{r['id']}/decision", {"decision": "approve"})
    assert other.status_code == 403 and other.json()["code"] == "leave.request.not_approver"
    no_reason = call(
        t["c_omar"], "post", f"{base}/requests/{r['id']}/decision", {"decision": "reject"}
    )
    assert no_reason.status_code == 400 and "reason" in no_reason.json()
    ok = call(t["c_omar"], "post", f"{base}/requests/{r['id']}/decision", {"decision": "approve"})
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert ok.json()["decided_by"] == "Omar Haddad"
    with org_context(t["org"]):
        assert ledger.balance(t["w_maya"], t["policy"]).days == D("7")
    again = call(
        t["c_omar"], "post", f"{base}/requests/{r['id']}/decision", {"decision": "approve"}
    )
    assert again.status_code == 400


def test_bulk_approve_10_requests_in_one_action(t: dict[str, Any]) -> None:
    base = t["base"]
    ids = []
    for week in range(10):  # ten one-day requests, Tuesdays from 7 July 2026
        day = d(2026, 7, 7) + dt.timedelta(weeks=week)
        worker = "w_lee" if week % 2 else "w_omar"
        made = file(t, worker, day, day)
        assert made.status_code == 201, made.content
        ids.append(made.json()["id"])
    # a request Priya (HR) filed herself is refused to her (no self-approval); the others go
    # through
    with org_context(t["org"]):
        from numo9.leave import requests as svc

        own = svc.create(t["w_maya"], t["policy"], d(2026, 9, 14), d(2026, 9, 14), user=t["priya"])
        svc.submit(own, t["priya"])
    answer = call(
        t["c_priya"],
        "post",
        f"{base}/requests/decisions",
        {"decision": "approve", "ids": [*ids, str(own.public_id)]},
    )
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["decided"] == ids and len(body["decided"]) == 10
    assert body["failed"] == [
        {
            "id": str(own.public_id),
            "code": "approval.self_approval",
            "detail": body["failed"][0]["detail"],
        }
    ]
    with org_context(t["org"]):
        approved = LeaveRequest.objects.filter(public_id__in=ids, status="approved").count()
        assert approved == 10
        assert LeaveEntry.objects.filter(request__public_id__in=ids, kind="taken").count() == 10
    reject = call(
        t["c_priya"], "post", f"{base}/requests/decisions", {"decision": "reject", "ids": ids}
    )
    assert reject.status_code == 400 and "reason" in reject.json()
    too_many = call(
        t["c_priya"],
        "post",
        f"{base}/requests/decisions",
        {"decision": "approve", "ids": [ids[0]] * 201},
    )
    assert too_many.status_code == 400


def test_inbox(t: dict[str, Any]) -> None:
    base = t["base"]
    maya = file(t, "w_maya", d(2026, 7, 13), d(2026, 7, 17)).json()
    lee = file(t, "w_lee", d(2026, 7, 15), d(2026, 7, 15)).json()
    omar = file(t, "w_omar", d(2026, 8, 3), d(2026, 8, 4)).json()  # no manager → HR
    assert omar["routed_to"] == "hr"
    omar_box = call(t["c_omar"], "get", f"{base}/inbox").json()
    assert omar_box["is_hr"] is False and omar_box["counts"] == {
        "waiting": 2,
        "all": 0,
        "decided": 0,
    }
    first = next(r for r in omar_box["results"] if r["id"] == maya["id"])
    assert first["flags"]["overlap"] == ["Lee Wong"]
    assert first["flags"]["department"]["code"] == "OPS"
    assert first["flags"]["negative"] is None and first["flags"]["holidays"] == []
    assert first["flags"]["after"] == "5"  # 10 − 5 days
    # "all" is HR's: someone else gets their own list
    assert call(t["c_omar"], "get", f"{base}/inbox", tab="all").json()["tab"] == "waiting"
    hr_box = call(t["c_priya"], "get", f"{base}/inbox").json()
    assert hr_box["is_hr"] is True and hr_box["counts"] == {"waiting": 1, "all": 3, "decided": 0}
    assert [r["id"] for r in hr_box["results"]] == [omar["id"]]
    every = call(t["c_priya"], "get", f"{base}/inbox", tab="all").json()
    assert {r["id"] for r in every["results"]} == {maya["id"], lee["id"], omar["id"]}
    assert call(t["c_maya"], "get", f"{base}/inbox").json()["counts"]["waiting"] == 0
    # an approved colleague no longer in the list still counts as an overlap
    call(t["c_omar"], "post", f"{base}/requests/{lee['id']}/decision", {"decision": "approve"})
    again = call(t["c_omar"], "get", f"{base}/inbox").json()["results"]
    assert [(r["id"], r["flags"]["overlap"]) for r in again] == [(maya["id"], ["Lee Wong"])]
    call(t["c_omar"], "post", f"{base}/requests/{maya['id']}/decision", {"decision": "approve"})
    decided = call(t["c_omar"], "get", f"{base}/inbox", tab="decided").json()
    assert {r["id"] for r in decided["results"]} == {maya["id"], lee["id"]}


def test_balances_statement_and_adjustment(t: dict[str, Any]) -> None:
    base, c = t["base"], t["c_priya"]
    file(t, "w_maya", d(2026, 7, 13), d(2026, 7, 14))  # 2 days pending
    rows = call(c, "get", f"{base}/balances").json()["results"]
    assert {(r["worker"]["name"], r["days"]) for r in rows} >= {("Maya Chen", "10")}
    one = call(
        c, "get", f"{base}/balances", worker=str(t["w_maya"].public_id), as_of="2026-07-01"
    ).json()["results"]
    [vac] = [r for r in one if r["policy"]["name"] == "Vacation (Ontario)"]
    assert (vac["days"], vac["pending"], vac["available"]) == ("10", "2", "8")
    ent = vac["entitlement"]
    assert (ent["years_of_service"], ent["pct"], ent["weeks"]) == (4, "4", "2")
    assert ent["next_step"] == {
        "on": "2026-09-01",
        "years": 5,
        "pct": "6",
        "weeks": "3",
        "days": None,
    }
    q = {"worker": str(t["w_maya"].public_id), "policy": str(t["policy"].public_id)}
    refused = call(c, "post", f"{base}/adjustments", {**q, "days": "1.5"})
    assert refused.status_code == 400 and refused.json()["reason"][0]
    made = call(
        c,
        "post",
        f"{base}/adjustments",
        {
            **q,
            "days": "1.5",
            "effective_date": "2026-07-02",
            "reason": "Carried from the old system",
        },
    )
    assert made.status_code == 201, made.content
    entry = made.json()
    assert (entry["kind"], entry["days"], entry["hours"], entry["created_by"]) == (
        "adjustment",
        "1.5",
        "11.25",
        "Priya Singh",
    )
    event = AuditEvent.objects.unscoped(reason="test").get(
        object_type="leave.LeaveEntry", object_id=entry["id"]
    )
    assert event.action == "leave.leaveentry.created" and event.actor_user_id == t["priya"].pk
    assert event.changes["reason"][1] == "Carried from the old system"
    statement = call(c, "get", f"{base}/balances/statement", **q, year="2026").json()
    assert statement["brought_forward"] == {"days": "0", "hours": "0"}
    assert [(x["kind"], x["balance_days"]) for x in statement["results"]] == [
        ("accrual", "10"),
        ("adjustment", "11.5"),
    ]
    assert (
        call(
            t["c_pay"], "post", f"{base}/adjustments", {**q, "days": "1", "reason": "x"}
        ).status_code
        == 403
    )


def test_calendar(t: dict[str, Any]) -> None:
    base, c = t["base"], t["c_priya"]
    file(t, "w_maya", d(2026, 5, 19), d(2026, 5, 20))
    lee = file(t, "w_lee", d(2026, 5, 25), d(2026, 5, 25)).json()
    call(t["c_omar"], "post", f"{base}/requests/{lee['id']}/decision", {"decision": "approve"})
    cal = call(c, "get", f"{base}/calendar", **{"from": "2026-05-01", "to": "2026-05-31"}).json()
    assert {w["name"] for w in cal["workers"]} == {"Maya Chen", "Omar Haddad", "Lee Wong"}
    assert [(e["worker_name"], e["status"]) for e in cal["entries"]] == [
        ("Maya Chen", "submitted"),
        ("Lee Wong", "approved"),
    ]
    assert [(h["jurisdiction"], h["code"], h["date"]) for h in cal["holidays"]] == [
        ("ON", "victoria_day", "2026-05-18")
    ]
    only = call(
        c,
        "get",
        f"{base}/calendar",
        status="approved",
        **{"from": "2026-05-01", "to": "2026-05-31"},
    ).json()
    assert [e["worker_name"] for e in only["entries"]] == ["Lee Wong"]
    dept = call(
        c,
        "get",
        f"{base}/calendar",
        department=str(t["ops"].public_id),
        **{"from": "2026-05-01", "to": "2026-05-31"},
    ).json()
    assert {w["name"] for w in dept["workers"]} == {"Maya Chen", "Lee Wong"}
    assert dept["workers"][0]["department"]["code"] == "OPS"
    long = call(c, "get", f"{base}/calendar", **{"from": "2026-01-01", "to": "2026-12-31"})
    assert long.status_code == 400 and long.json()["to"][0]


def test_permissions(t: dict[str, Any]) -> None:
    base = t["base"]
    pay, emp = t["c_pay"], t["c_sam"]
    assert call(pay, "get", f"{base}/policies").status_code == 200
    assert call(
        pay, "post", f"{base}/policies", {"name": "X", "leave_type": "sick"}
    ).status_code == (403)
    assert call(emp, "get", f"{base}/policies").status_code == 403
    assert (
        call(
            emp, "get", f"{base}/calendar", **{"from": "2026-05-01", "to": "2026-05-02"}
        ).status_code
        == 403
    )
    assert call(emp, "get", f"{base}/inbox").status_code == 200  # every member: their inbox


def test_402_without_payroll(t: dict[str, Any]) -> None:
    subscribe(t["org"], package("accounting_only", ["accounting"]))
    answer = call(t["c_dana"], "get", f"{t['base']}/policies")
    assert answer.status_code == 402 and answer.json()["feature"] == "payroll.hr_leave.read"
    assert answer.json()["product"] == "payroll"


def test_openapi_and_tenant_sweep(t: dict[str, Any]) -> None:
    paths = t["c_dana"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "policies",
        "policies/{public_id}",
        "requests",
        "requests/preview",
        "requests/decisions",
        "requests/{public_id}",
        "requests/{public_id}/status",
        "requests/{public_id}/decision",
        "inbox",
        "balances",
        "balances/statement",
        "adjustments",
        "calendar",
    ):
        assert f"/api/v1/o/{{org}}/leave/{route}" in paths
    results = run_sweep(urlconf="tests.leave_sweep_urls")
    assert len(results) == 13
    assert [r.problems for r in results if not r.ok] == []
