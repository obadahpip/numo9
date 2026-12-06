"""N-02-T16 (backend) — gap-51: approved timesheet hours appear on the draft run.

Approved / billed J-02 time of the worker's person (matched by email — the M-06 seam) in the run's
period becomes an hourly employee's regular hours; drafts, submitted or rejected time and time
outside the period don't count; salaried employees are reported without a pay change; a worker
without a person is reported; re-import replaces; the endpoint answers the report and the grid.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.payroll import timesheet_import
from numo9.payroll.population import create_regular_run
from numo9.payroll.runs import PayRunRefused, calculate
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import PERIOD, chart_org, employee, payroll_team, schedule
from tests.people_helpers import link_matching
from tests.project_helpers import project
from tests.timesheet_helpers import entry, member

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    sched = schedule(org)
    liam = employee(
        org,
        sched,
        "Liam",
        "Roy",
        pay_basis="hourly",
        hourly_rate=Decimal("25.00"),
        hours_per_period=Decimal("80"),
    )
    maya = employee(org, sched, "Maya", "Chen")
    employee(org, sched, "Noah", "Kim")  # not linked to anyone: no person to read time from
    liam_user = member(org, "LIAM.ROY@mapleandpine.ca", "Liam Roy")
    maya_user = member(org, "maya.chen@mapleandpine.ca", "Maya Chen")
    link_matching(org, (liam, maya), (liam_user, maya_user))  # self-service links (M-06)
    reno = project(org, "RENO-24", "Kitchen renovation")
    for day, minutes in (
        (dt.date(2026, 11, 23), 480),
        (dt.date(2026, 11, 24), 450),
        (dt.date(2026, 12, 1), 525),
    ):
        entry(liam_user, reno, day, minutes, status="approved")
    entry(liam_user, reno, dt.date(2026, 12, 2), 120, status="billed")
    entry(liam_user, reno, dt.date(2026, 12, 3), 300, status="submitted")  # not approved
    entry(liam_user, reno, dt.date(2026, 12, 4), 300, status="draft")
    entry(liam_user, reno, dt.date(2026, 12, 8), 480, status="approved")  # after the period
    entry(maya_user, reno, dt.date(2026, 11, 25), 240, status="approved")
    pay_run = create_regular_run(sched, *PERIOD, user=team["dana"])
    return {"org": org, "run": pay_run, "liam": liam, "maya": maya, **team}


def _line(pay_run: Any, first: str) -> Any:
    with org_context(pay_run.organisation):
        return pay_run.lines.select_related("worker").get(worker__legal_first_name=first)


def test_approved_hours_appear_on_the_draft_run(ctx: dict[str, Any]) -> None:
    pay_run = ctx["run"]
    assert _line(pay_run, "Liam").hours == Decimal("80.00")
    report = {r.worker: r for r in timesheet_import.import_timesheets(pay_run, ctx["dana"])}
    # 480 + 450 + 525 + 120 minutes = 26.25 hours (approved and billed, inside the period).
    assert report["Liam Roy"].action == "imported" and report["Liam Roy"].hours == "26.25"
    assert report["Liam Roy"].entries == 4
    assert report["Maya Chen"].action == "salaried" and report["Maya Chen"].hours == "4.00"
    assert report["Noah Kim"].action == "no_user"
    liam = _line(pay_run, "Liam")
    assert liam.hours == Decimal("26.25") and liam.gross == Decimal("656.25")
    with org_context(ctx["org"]):
        item = liam.items.get(code="hourly")
    assert item.manual and item.quantity == Decimal("26.25")
    assert item.description == "Approved timesheet hours"
    assert _line(pay_run, "Maya").gross == Decimal("2615.38")  # salary unchanged
    # Re-import replaces; re-population keeps the imported hours.
    timesheet_import.import_timesheets(pay_run, ctx["dana"])
    calculated = calculate(pay_run, ctx["dana"])
    assert _line(calculated, "Liam").hours == Decimal("26.25")


def test_import_on_a_submitted_run_is_refused(ctx: dict[str, Any]) -> None:
    from numo9.payroll.approvals import submit_for_approval

    pay_run = submit_for_approval(calculate(ctx["run"], ctx["dana"]), ctx["dana"])
    with pytest.raises(PayRunRefused) as refused:
        timesheet_import.import_timesheets(pay_run, ctx["dana"])
    assert refused.value.code == "payroll.run.not_editable"


def test_worker_user_seam(ctx: dict[str, Any]) -> None:
    saved = list(timesheet_import.WORKER_USER)
    try:
        timesheet_import.register_worker_user(lambda worker: None)
        report = timesheet_import.import_timesheets(ctx["run"], ctx["dana"])
        assert {r.action for r in report} == {"no_user"}
    finally:
        timesheet_import.WORKER_USER[:] = saved


def test_endpoint_returns_the_report_and_the_grid(ctx: dict[str, Any]) -> None:
    client = Client()
    client.force_login(ctx["dana"])
    url = f"/api/v1/o/{ctx['org'].public_id}/payroll/runs/{ctx['run'].public_id}"
    response = client.post(f"{url}/import-timesheets")
    assert response.status_code == 200, response.content
    body = response.json()
    imported = {r["worker"]: r for r in body["imported"]}
    assert imported["Liam Roy"]["hours"] == "26.25"
    lines = {r["worker"]["name"]: r for r in body["lines"]}
    assert lines["Liam Roy"]["hours"] == "26.25" and lines["Liam Roy"]["gross"] == "656.25"
    clerk = member(ctx["org"], "clerk@mapleandpine.ca", "Clerk")
    other = Client()
    other.force_login(clerk)
    assert other.post(f"{url}/import-timesheets").status_code == 403
