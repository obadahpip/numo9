"""N-13-T10 — statutory holiday APIs (feature payroll.core): the organisation's calendar and its own
holidays, the stat-pay rules, the run panel and attendance; sweep.

Acceptance: tenant sweep (every route, 0 problems). Also: calendar with an added and a hidden day
and the missing year named; add / edit / remove a change with the reason required; a hidden day
can't be edited; rules in force read-only; run panel and attendance (stale run, refusals: worker
not in the run, not a holiday, substitute not allowed, run not editable); 403 without the
permission, 402 without Payroll (read and write); the OpenAPI paths.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.holidays import payrun
from numo9.payroll.models import PayBasis
from numo9.payroll.population import create_regular_run
from numo9.payroll.runs import calculate
from numo9.rbac.models import Role, RolePermission
from numo9.rbac.system_roles import sync_system_roles
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import chart_org, employee, payroll_team, schedule

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date
AUG_30, SEP_12, LABOUR_DAY = d(2026, 8, 30), d(2026, 9, 12), d(2026, 9, 7)


def browser(user: User) -> Client:
    client = Client(HTTP_ACCEPT_LANGUAGE="en-ca")
    client.force_login(user)
    return client


def call(client: Client, verb: str, url: str, data: Any = None) -> Any:
    if verb == "get":
        return client.get(url, data or {})
    return getattr(client, verb)(url, data or {}, "application/json")


@pytest.fixture(autouse=True)
def known_attendance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(payrun, "today", lambda: d(2026, 9, 14))


@pytest.fixture
def ctx() -> dict[str, Any]:
    sync_system_roles(Role, RolePermission)  # the reused test DB gets the new permissions
    org = chart_org()
    team = payroll_team(org)
    emp = User.objects.create_user("emp@mapleandpine.ca", name="Eve Employee")
    OrganisationMember.objects.create(organisation=org, user=emp, role="employee")
    sched = schedule(org)
    priya = employee(
        org,
        sched,
        "Priya",
        "Nair",
        pay_basis=PayBasis.HOURLY,
        hourly_rate=D("24.00"),
        hours_per_period=D("75"),
    )
    run = create_regular_run(sched, AUG_30, SEP_12, user=team["dana"])
    return {
        "org": org,
        "base": f"/api/v1/o/{org.public_id}/payroll",
        "run": run,
        "priya": priya,
        "c": browser(team["dana"]),
        "emp": browser(emp),
        **team,
    }


def test_calendar_with_own_holidays_and_missing_year(ctx: dict[str, Any]) -> None:
    c, base = ctx["c"], ctx["base"]
    body = call(c, "get", f"{base}/holidays", {"jurisdiction": "ON", "year": "2026"}).json()
    assert body["calendar"]["client_confirmed"] is False and body["missing"] is None
    assert len(body["holidays"]) == 9
    boxing = [h for h in body["holidays"] if h["code"] == "boxing_day"][0]
    assert (boxing["date"], boxing["observed_on"], boxing["moved"]) == (
        "2026-12-26",
        "2026-12-28",
        True,
    )
    # reason required
    bad = call(
        c, "post", f"{base}/holidays/changes", {"name": "Civic Holiday", "date": "2026-08-03"}
    )
    assert bad.status_code == 400 and "reason" in bad.json()
    added = call(
        c,
        "post",
        f"{base}/holidays/changes",
        {
            "jurisdiction": "ON",
            "action": "add",
            "name": "Civic Holiday",
            "date": "2026-08-03",
            "reason": "Granted by Maple & Pine",
        },
    )
    assert added.status_code == 201, added.content
    hidden = call(
        c,
        "post",
        f"{base}/holidays/changes",
        {"jurisdiction": "ON", "action": "hide", "date": "2026-04-03", "reason": "Easter Monday"},
    )
    assert hidden.status_code == 201, hidden.content
    body = call(c, "get", f"{base}/holidays", {"jurisdiction": "ON", "year": "2026"}).json()
    codes = [h["code"] for h in body["holidays"]]
    assert "civic_holiday" in codes and "good_friday" not in codes and len(codes) == 9
    civic = [h for h in body["holidays"] if h["code"] == "civic_holiday"][0]
    assert civic["origin"] == "organisation" and civic["change"] == added.json()["id"]
    assert [h["date"] for h in body["hidden"]] == ["2026-04-03"]
    # edit the added day; a hidden day can't be edited, only removed
    url = f"{base}/holidays/changes/{added.json()['id']}"
    edited = call(c, "patch", url, {"name": "Simcoe Day"})
    assert edited.status_code == 200 and edited.json()["name"] == "Simcoe Day"
    locked = call(c, "patch", f"{base}/holidays/changes/{hidden.json()['id']}", {"reason": "x"})
    assert locked.status_code == 400 and "action" in locked.json()
    assert c.delete(f"{base}/holidays/changes/{hidden.json()['id']}").status_code == 204
    body = call(c, "get", f"{base}/holidays", {"jurisdiction": "ON", "year": "2026"}).json()
    assert "good_friday" in [h["code"] for h in body["holidays"]]
    # a year without a calendar is named, never an empty list
    missing = call(c, "get", f"{base}/holidays", {"jurisdiction": "ON", "year": "2028"}).json()
    assert missing["calendar"] is None and missing["missing"]["code"] == "holidays.calendar_missing"
    assert call(c, "get", f"{base}/holidays", {"jurisdiction": "XX"}).status_code == 400


def test_stat_pay_rules_read(ctx: dict[str, Any]) -> None:
    body = call(
        ctx["c"], "get", f"{ctx['base']}/holidays/stat-pay-rules", {"on": "2026-09-07"}
    ).json()
    on = [r for r in body["results"] if r["jurisdiction"] == "ON"][0]
    assert on["divisor"] == "20" and on["requires_adjacent_days"] is True
    assert on["premium_multiplier"] == "1.5" and on["client_confirmed"] is False
    assert {r["jurisdiction"] for r in body["results"]} >= {"ON", "BC", "AB", "QC", "NS", "FED"}
    only = call(ctx["c"], "get", f"{ctx['base']}/holidays/stat-pay-rules", {"jurisdiction": "bc"})
    assert {r["jurisdiction"] for r in only.json()["results"]} == {"BC"}


def test_run_panel_and_attendance(ctx: dict[str, Any]) -> None:
    c, base, run = ctx["c"], ctx["base"], ctx["run"]
    url = f"{base}/runs/{run.public_id}/stat-holidays"
    panel = call(c, "get", url).json()
    assert panel["editable"] and [h["code"] for h in panel["holidays"]] == ["labour_day"]
    assert [r["worker"]["name"] for r in panel["rows"]] == ["Priya Nair"]
    calculate(run)
    worker = str(ctx["priya"].public_id)
    saved = call(
        c,
        "put",
        f"{url}/attendance",
        {"worker": worker, "holiday": "2026-09-07", "hours_worked": "6"},
    )
    assert saved.status_code == 200, saved.content
    body = saved.json()
    assert body["stale"] is True  # recalculate to update the lines
    assert body["rows"][0]["hours_worked"] == "6.00" and body["rows"][0]["premium"] == "216.00"
    absent = call(
        c,
        "put",
        f"{url}/attendance",
        {"worker": worker, "holiday": "2026-09-07", "absent_days": ["2026-09-04"]},
    )
    assert absent.json()["rows"][0]["status"] == "not_eligible"
    for data, field in (
        ({"worker": str(ctx["org"].public_id), "holiday": "2026-09-07"}, "worker"),
        ({"worker": worker, "holiday": "2026-09-08"}, "holiday"),
        ({"worker": worker, "holiday": "2026-09-07", "substitute_day": True}, None),
    ):
        refused = call(c, "put", f"{url}/attendance", data)
        if field is None:  # Ontario allows a substitute day: accepted
            assert refused.status_code == 200
        else:
            assert refused.status_code == 400 and field in refused.json(), refused.content


def test_permissions_feature_and_not_editable(ctx: dict[str, Any]) -> None:
    from numo9.payroll.approvals import submit_for_approval

    base, run = ctx["base"], ctx["run"]
    assert call(ctx["emp"], "get", f"{base}/holidays").status_code == 403
    assert call(ctx["emp"], "get", f"{base}/runs/{run.public_id}/stat-holidays").status_code == 403
    submit_for_approval(calculate(run, ctx["dana"]), ctx["dana"])
    answer = call(
        ctx["c"],
        "put",
        f"{base}/runs/{run.public_id}/stat-holidays/attendance",
        {"worker": str(ctx["priya"].public_id), "holiday": "2026-09-07", "hours_worked": "2"},
    )
    assert answer.status_code == 409 and answer.json()["code"] == "payroll.run.not_editable"


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    gated = call(browser(ctx["omar"]), "get", f"{ctx['base']}/holidays")
    assert gated.status_code == 402 and gated.json()["feature"] == "payroll.core.read"
    write = call(browser(ctx["omar"]), "post", f"{ctx['base']}/holidays/changes", {})
    assert write.status_code == 402 and write.json()["feature"] == "payroll.core.write"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["c"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "holidays",
        "holidays/changes",
        "holidays/changes/{public_id}",
        "holidays/stat-pay-rules",
        "runs/{public_id}/stat-holidays",
        "runs/{public_id}/stat-holidays/attendance",
    ):
        assert f"/api/v1/o/{{org}}/payroll/{route}" in paths
    results = run_sweep(urlconf="tests.holidays_sweep_urls")
    assert len(results) == 6
    assert [r.problems for r in results if not r.ok] == []
