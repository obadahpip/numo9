"""N-02-T13 — APIs /payroll/schedules and /payroll/runs (+ calculate, submit, approve, post,
reverse), feature payroll.core: the full lifecycle over HTTP, the grid, pre-flight, permissions,
402 without Payroll, OpenAPI and the tenant sweep (tests/test_payroll_runs_api.py runs the sweep
over every payroll route).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.payroll import runs as machine
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import STATUTORY_ITEMS, chart_org, employee, payroll_team

pytestmark = pytest.mark.django_db


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def statutory(run: Any, line: Any) -> None:
    """A stand-in for N-04's statutory engine: synthetic statutory items on every line."""
    from numo9.payroll.models import PayRunItem

    PayRunItem.objects.filter(line=line, manual=False, kind__in=["statutory", "employer"]).delete()
    for sort, (kind, code, amount) in enumerate(STATUTORY_ITEMS, start=10):
        PayRunItem(
            organisation_id=line.organisation_id,
            line=line,
            kind=kind,
            code=code,
            amount=Decimal(amount),
            sort=sort,
        ).save()


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    base = f"/api/v1/o/{org.public_id}/payroll"
    return {"org": org, "base": base, **team}


def _schedule(ctx: dict[str, Any]) -> dict[str, Any]:
    response = browser(ctx["dana"]).post(
        f"{ctx['base']}/schedules",
        {
            "name": "Bi-weekly staff",
            "frequency": "biweekly",
            "anchor_date": "2026-01-04",
            "pay_date_offset_days": 6,
            "holiday_jurisdiction": "ON",
        },
        "application/json",
    )
    assert response.status_code == 201, response.content
    body: dict[str, Any] = response.json()
    return body


def test_schedules_crud_and_periods(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    created = _schedule(ctx)
    assert created["periods_per_year"] == 26 and created["frequency_label"] == "Bi-weekly"
    assert created["employees"] == 0 and created["has_runs"] is False
    assert len(created["upcoming"]) == 6
    listed = client.get(f"{ctx['base']}/schedules").json()["results"]
    assert [s["name"] for s in listed] == ["Bi-weekly staff"]
    url = f"{ctx['base']}/schedules/{created['id']}"
    year = client.get(f"{url}/periods", {"year": 2026}).json()
    assert year["pay_dates"] == 26 and year["extra"] is False
    assert year["results"][24]["pay_date"] == "2026-12-11"
    assert year["results"][25]["pay_date"] == "2026-12-24"  # Christmas → Thursday
    nxt = client.get(f"{url}/periods", {"from": "2026-12-01", "count": "3"}).json()["results"]
    assert [p["pay_date"] for p in nxt] == ["2026-12-11", "2026-12-24", "2027-01-08"]
    assert client.get(f"{url}/periods", {"year": "x"}).status_code == 400
    renamed = client.patch(url, {"name": "Staff (bi-weekly)"}, "application/json")
    assert renamed.status_code == 200 and renamed.json()["name"] == "Staff (bi-weekly)"
    bad = client.post(
        f"{ctx['base']}/schedules",
        {"name": "Semi", "frequency": "semi_monthly", "anchor_date": "2026-01-05"},
        "application/json",
    )
    assert bad.status_code == 400
    assert bad.json()["anchor_date"][0].startswith("Semi-monthly periods run")
    assert client.delete(url).status_code == 204
    assert client.get(f"{ctx['base']}/schedules").json()["results"] == []
    assert client.get(url).status_code == 404


def test_schedule_preview_flags_the_27th_pay_date(ctx: dict[str, Any]) -> None:
    body = (
        browser(ctx["dana"])
        .post(
            f"{ctx['base']}/schedules/preview",
            {
                "frequency": "biweekly",
                "anchor_date": "2025-12-19",
                "pay_date_offset_days": 0,
                "holiday_rule": "none",
                "holiday_jurisdiction": "ON",
            },
            "application/json",
        )
        .json()
    )
    assert body["id"] is None and len(body["upcoming"]) == 6
    from numo9.payroll.schedules_api import today

    if today().year <= 2026:
        assert 2026 in body["extra_period_years"]


def test_full_lifecycle_over_http(ctx: dict[str, Any]) -> None:
    sched = _schedule(ctx)
    from numo9.payroll.models import PaySchedule

    with org_context(ctx["org"]):
        row = PaySchedule.objects.get(public_id=sched["id"])
    employee(ctx["org"], row, "Maya", "Chen")
    employee(
        ctx["org"],
        row,
        "Liam",
        "Roy",
        pay_basis="hourly",
        hourly_rate=Decimal("25.00"),
        hours_per_period=Decimal("80"),
    )
    dana, omar = browser(ctx["dana"]), browser(ctx["omar"])
    created = dana.post(
        f"{ctx['base']}/runs",
        {"run_type": "regular", "schedule": sched["id"], "period_start": "2026-11-25"},
        "application/json",
    )
    assert created.status_code == 201, created.content
    run = created.json()
    assert (run["period_start"], run["period_end"], run["pay_date"]) == (
        "2026-11-22",
        "2026-12-05",
        "2026-12-11",
    )
    assert run["status"] == "draft" and run["employees"] == 2
    assert run["period"] == {
        "number": 25,
        "pay_dates_in_year": 26,
        "periods_per_year": 26,
        "extra": False,
        "scheduled_pay_date": "2026-12-11",
    }
    again = dana.post(
        f"{ctx['base']}/runs",
        {"run_type": "regular", "schedule": sched["id"], "period_start": "2026-12-01"},
        "application/json",
    )
    assert again.status_code == 409 and again.json()["code"] == "payroll.run.period_taken"
    url = f"{ctx['base']}/runs/{run['id']}"

    # The grid: Liam's hours changed, a one-off bonus for Maya.
    grid = dana.get(f"{url}/lines").json()
    liam = next(r for r in grid["lines"] if r["worker"]["name"] == "Liam Roy")
    maya = next(r for r in grid["lines"] if r["worker"]["name"] == "Maya Chen")
    assert liam["hours"] == "80.00" and liam["gross"] == "2000.00"
    changed = dana.patch(
        f"{url}/lines",
        {
            "changes": [
                {"op": "set_hours", "line": liam["id"], "hours": "76.50"},
                {
                    "op": "add_item",
                    "line": maya["id"],
                    "kind": "earning",
                    "code": "bonus",
                    "amount": "250.00",
                    "description": "Spot bonus",
                },
            ]
        },
        "application/json",
    )
    assert changed.status_code == 200, changed.content
    lines = {r["worker"]["name"]: r for r in changed.json()["lines"]}
    assert lines["Liam Roy"]["hours"] == "76.50" and lines["Liam Roy"]["gross"] == "1912.50"
    assert lines["Maya Chen"]["gross"] == "2865.38"
    # All or none: a bad change leaves everything as it was.
    refused = dana.patch(
        f"{url}/lines",
        {
            "changes": [
                {"op": "set_hours", "line": liam["id"], "hours": "10"},
                {"op": "set_hours", "line": maya["id"], "hours": "10"},
            ]
        },
        "application/json",
    )
    assert refused.status_code == 400
    after = {r["worker"]["name"]: r for r in dana.get(f"{url}/lines").json()["lines"]}
    assert after["Liam Roy"]["hours"] == "76.50"

    preflight = dana.get(f"{url}/preflight").json()
    assert preflight["ok"] is False  # TD1 records don't exist yet (M-04-T04 seam)
    assert "payroll.preflight.td1_missing" in [c["code"] for c in preflight["checks"]]

    machine.CALCULATORS.append(statutory)
    try:
        calculated = dana.post(f"{url}/calculate")
    finally:
        machine.CALCULATORS.remove(statutory)
    assert calculated.status_code == 200, calculated.content
    body = calculated.json()
    assert body["status"] == "calculated" and body["stale"] is False
    # Hours typed on the grid survive the re-population; the statutory stand-in ran.
    assert body["totals"]["gross"] == "4777.88"
    assert body["totals"]["employee_deductions"] == "1136.00"
    assert dana.post(f"{url}/submit").json()["status"] == "submitted"
    approved = omar.post(f"{url}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    posted = dana.post(f"{url}/post", {"confirmation": run["number"]}, "application/json")
    assert posted.status_code == 200 and posted.json()["status"] == "posted"
    no_reason = omar.post(f"{url}/reverse", {}, "application/json")
    assert no_reason.status_code == 409
    assert no_reason.json()["code"] == "payroll.run.reason_required"
    reversed_ = omar.post(f"{url}/reverse", {"reason": "Wrong hours"}, "application/json")
    assert reversed_.status_code == 201, reversed_.content
    reversal = reversed_.json()
    assert reversal["run_type"] == "reversal" and reversal["reverses"]["id"] == run["id"]
    assert reversal["totals"]["gross"] == "-4777.88"
    assert dana.get(url).json()["status"] == "voided"

    listed = dana.get(f"{ctx['base']}/runs").json()
    assert listed["count"] == 2 and listed["status_counts"]["voided"] == 1
    assert {r["run_type"] for r in listed["results"]} == {"regular", "reversal"}
    voided = dana.get(f"{ctx['base']}/runs", {"status": "voided"}).json()
    assert [r["id"] for r in voided["results"]] == [run["id"]]
    assert voided["results"][0]["employees"] == 2
    found = dana.get(f"{ctx['base']}/runs", {"q": run["number"]}).json()["results"]
    assert [r["id"] for r in found] == [run["id"]]


def test_off_cycle_create_send_back_mark_paid_and_discard(ctx: dict[str, Any]) -> None:
    from tests.people_helpers import worker

    person = worker(ctx["org"], status="active")
    dana, omar = browser(ctx["dana"]), browser(ctx["omar"])
    missing = dana.post(f"{ctx['base']}/runs", {"run_type": "bonus"}, "application/json")
    assert missing.status_code == 400 and "pay_date" in missing.json()
    bonus = dana.post(
        f"{ctx['base']}/runs",
        {"run_type": "bonus", "pay_date": "2026-12-18", "workers": [str(person.public_id)]},
        "application/json",
    ).json()
    assert bonus["run_type"] == "bonus" and bonus["tax_method"] == "bonus"
    assert bonus["employees"] == 1 and bonus["period"] is None
    url = f"{ctx['base']}/runs/{bonus['id']}"
    line = dana.get(f"{url}/lines").json()["lines"][0]
    dana.patch(
        f"{url}/lines",
        {
            "changes": [
                {
                    "op": "add_item",
                    "line": line["id"],
                    "kind": "earning",
                    "code": "bonus",
                    "amount": "1000.00",
                }
            ]
        },
        "application/json",
    )
    assert dana.post(f"{url}/calculate").json()["status"] == "calculated"
    assert dana.post(f"{url}/submit").json()["status"] == "submitted"
    back = omar.post(f"{url}/send-back", {"reason": "Check the amount"}, "application/json")
    assert back.status_code == 200 and back.json()["status"] == "calculated"
    assert omar.post(f"{url}/mark-paid").status_code == 409
    gone = dana.delete(url)
    assert gone.status_code == 204 and dana.get(url).status_code == 404
    regular = dana.post(f"{ctx['base']}/runs", {"run_type": "regular"}, "application/json")
    assert regular.status_code == 400 and "schedule" in regular.json()


def test_permissions(ctx: dict[str, Any]) -> None:
    sched = _schedule(ctx)
    clerk = User.objects.create_user("clerk@mapleandpine.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    client = browser(clerk)
    assert client.get(f"{ctx['base']}/runs").status_code == 403
    assert client.get(f"{ctx['base']}/schedules").status_code == 403
    hr = User.objects.create_user("hr@mapleandpine.ca", name="HR person")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    assert (
        browser(hr)
        .post(f"{ctx['base']}/runs", {"schedule": sched["id"]}, "application/json")
        .status_code
        == 403
    )


def test_402_without_the_payroll_product(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))  # before any request
    read = browser(ctx["omar"]).get(f"{ctx['base']}/runs")
    assert read.status_code == 402 and read.json()["feature"] == "payroll.core.read"
    write = browser(ctx["omar"]).post(f"{ctx['base']}/schedules", {}, "application/json")
    assert write.status_code == 402 and write.json()["feature"] == "payroll.core.write"


def test_frequency_frozen_once_runs_use_the_schedule(ctx: dict[str, Any]) -> None:
    sched = _schedule(ctx)
    dana = browser(ctx["dana"])
    dana.post(
        f"{ctx['base']}/runs",
        {"run_type": "regular", "schedule": sched["id"], "period_start": "2026-11-25"},
        "application/json",
    )
    url = f"{ctx['base']}/schedules/{sched['id']}"
    refused = dana.patch(url, {"frequency": "weekly"}, "application/json")
    assert refused.status_code == 400
    assert refused.json()["frequency"][0].startswith("Pay runs already use")
    assert dana.patch(url, {"pay_date_offset_days": 5}, "application/json").status_code == 200


def test_openapi_documents_the_routes(ctx: dict[str, Any]) -> None:
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    base = "/api/v1/o/{org}/payroll"
    for route in (
        "/schedules",
        "/schedules/preview",
        "/schedules/{public_id}",
        "/schedules/{public_id}/periods",
        "/runs",
        "/runs/{public_id}/lines",
        "/runs/{public_id}/preflight",
        "/runs/{public_id}/calculate",
        "/runs/{public_id}/submit",
        "/runs/{public_id}/send-back",
        "/runs/{public_id}/mark-paid",
        "/runs/{public_id}/reverse",
    ):
        assert f"{base}{route}" in paths, route


def test_dates_in_the_grid_period(ctx: dict[str, Any]) -> None:
    """A joiner mid-period shows days paid of days in the period on the grid (N-02-T07)."""
    sched = _schedule(ctx)
    from numo9.payroll.models import PaySchedule

    with org_context(ctx["org"]):
        row = PaySchedule.objects.get(public_id=sched["id"])
    employee(ctx["org"], row, "Ana", "Silva", hire_date=dt.date(2026, 11, 27))
    dana = browser(ctx["dana"])
    run = dana.post(
        f"{ctx['base']}/runs",
        {"run_type": "regular", "schedule": sched["id"], "period_start": "2026-11-22"},
        "application/json",
    ).json()
    line = dana.get(f"{ctx['base']}/runs/{run['id']}/lines").json()["lines"][0]
    assert (line["days_paid"], line["days_in_period"]) == (9, 14)
