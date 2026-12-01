"""J-02-T12 — the timesheet report (K-01 engine): hours by person, project or billable.

Acceptance (data validation): totals = entries — every row is the sum of its entries and the total
equals the sum of every entry of the selection, the same minutes the timesheet list totals (even
when rows round: three 20-minute entries are 1.00 h, not 0.99). Also the status, project and
person parameters, the API run, the catalogue entry and the permission.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.reports.engine import ReportError, registry
from numo9.tenancy.context import org_context
from numo9.timesheets.models import PersonRate, TimeEntry, TimeEntryStatus
from tests.project_helpers import project, task
from tests.timesheet_helpers import MONDAY, books, entry

pytestmark = pytest.mark.django_db
D = Decimal
RANGE = {"date_from": "2026-11-23", "date_to": "2026-11-29"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Alex (cost 40/h) and Jo (cost 35/h) on RENO-24 (task Demolition at 95/h) and FIT-07 (80/h,
    no task rate). Approved unless said otherwise.

    =====  ======  =========  ==========  ========  ==========================
    who    day     project    minutes     billable  status
    =====  ======  =========  ==========  ========  ==========================
    Alex   Mon     RENO demo  450         yes       approved
    Alex   Tue     RENO demo  20 × 3      yes       approved (three entries)
    Alex   Wed     FIT        90          no        approved
    Jo     Mon     FIT        120         yes       billed
    Jo     Tue     FIT        60          yes       submitted (not recorded)
    Jo     Sun+1   RENO       30          yes       approved, next week (out)
    =====  ======  =========  ==========  ========  ==========================
    """
    ctx = books()
    org = ctx["org"]
    fit = project(org, "FIT-07", "Store fit-out", hourly_rate=D("80"))
    demo = task(ctx["reno"], "Demolition", rate=D("95"))
    with org_context(org):
        PersonRate(organisation=org, user=ctx["alex"], cost_rate=D("40")).save()
        PersonRate(organisation=org, user=ctx["jo"], cost_rate=D("35")).save()

    def add(who: str, day: int, target: Any, minutes: int, **fields: Any) -> TimeEntry:
        from numo9.timesheets.rates import apply_rates

        status = fields.pop("status", TimeEntryStatus.APPROVED)
        made = entry(ctx[who], target, MONDAY + dt.timedelta(days=day), minutes, **fields)
        with org_context(org):
            apply_rates(made)
            made.status = status
            made.save()
        return made

    add("alex", 0, ctx["reno"], 450, task=demo)
    for _ in range(3):
        add("alex", 1, ctx["reno"], 20, task=demo)
    add("alex", 2, fit, 90, billable=False)
    add("jo", 0, fit, 120, status=TimeEntryStatus.BILLED)
    add("jo", 1, fit, 60, status=TimeEntryStatus.SUBMITTED)
    add("jo", 7, ctx["reno"], 30)
    ctx["client"] = Client()
    ctx["client"].force_login(ctx["owner"])
    return ctx


def run(ctx: dict[str, Any], **params: Any) -> Any:
    return registry.get("timesheet").run(ctx["org"], {**RANGE, **params})


def test_totals_equal_the_entries(ctx: dict[str, Any]) -> None:
    result = run(ctx)
    rows = {row.label: row.values for row in result.rows}
    assert rows == {
        # 450 + 60 + 90 = 600 min; billable 510; value 510/60 × 95; cost 600/60 × 40
        "Alex Morin": [D("10.00"), D("8.50"), D("1.50"), D("807.50"), D("400.00")],
        "Jo Tremblay": [D("2.00"), D("2.00"), D("0.00"), D("160.00"), D("70.00")],
    }
    (total,) = result.totals
    assert total.values == [D("12.00"), D("10.50"), D("1.50"), D("967.50"), D("470.00")]
    # The same selection through the timesheet list: Σ entries.
    with org_context(ctx["org"]):
        recorded = TimeEntry.objects.filter(
            date__range=(MONDAY, MONDAY + dt.timedelta(days=6)),
            status__in=(TimeEntryStatus.APPROVED, TimeEntryStatus.BILLED),
        )
        assert sum(e.minutes or 0 for e in recorded) == 720 == total.values[0] * 60
    listed = (
        ctx["client"]
        .get(
            f"/api/v1/o/{ctx['org'].public_id}/time-entries",
            {"from": RANGE["date_from"], "to": RANGE["date_to"], "status": "approved,billed"},
        )
        .json()
    )
    assert listed["totals"]["minutes"] == 720
    assert D(listed["totals"]["amount"]) == D("967.50") and D(listed["totals"]["cost"]) == D(
        "470.00"
    )


def test_rounded_rows_still_total_the_entries(ctx: dict[str, Any]) -> None:
    by_day = run(ctx, group_by="project", project="RENO-24")
    (row,) = by_day.rows
    assert row.values[0] == D("8.50")  # 450 + 3 × 20
    with org_context(ctx["org"]):
        TimeEntry.objects.filter(minutes=450).update(minutes=40)  # now 40 + 3 × 20 = 100 min
    result = run(ctx, group_by="project", project="reno-24")
    assert result.rows[0].values[0] == D("1.67") and result.totals[0].values[0] == D("1.67")


def test_group_by_project_and_billable(ctx: dict[str, Any]) -> None:
    projects = run(ctx, group_by="project")
    assert [(r.key, r.values[0]) for r in projects.rows] == [
        ("project:FIT-07", D("3.50")),
        ("project:RENO-24", D("8.50")),
    ]
    billable = run(ctx, group_by="billable")
    assert [(r.label, r.values[0]) for r in billable.rows] == [
        ("Billable", D("10.50")),
        ("Non-billable", D("1.50")),
    ]
    assert projects.totals[0].values == billable.totals[0].values == run(ctx).totals[0].values


def test_status_and_person_parameters(ctx: dict[str, Any]) -> None:
    assert run(ctx, status="submitted").totals[0].values[0] == D("1.00")
    assert run(ctx, status="all").totals[0].values[0] == D("13.00")
    assert [r.label for r in run(ctx, person="jo@").rows] == ["Jo Tremblay"]
    with pytest.raises(ReportError):
        run(ctx, date_from="2026-11-30", date_to="2026-11-01")


def test_through_the_reports_api(ctx: dict[str, Any]) -> None:
    base = f"/api/v1/o/{ctx['org'].public_id}/reports"
    body = ctx["client"].get(f"{base}/timesheet/run", RANGE).json()
    assert [c["key"] for c in body["columns"]] == [
        "hours",
        "billable_hours",
        "non_billable_hours",
        "billable_value",
        "cost",
    ]
    assert body["totals"][0]["values"] == ["12.00", "10.50", "1.50", "967.50", "470.00"]
    catalogue = ctx["client"].get(base).json()
    found = [r for c in catalogue["categories"] for r in c["reports"] if r["id"] == "timesheet"]
    assert found and found[0]["feature"] == "accounting.project_time.read"
    employee = Client()
    employee.force_login(ctx["alex"])
    assert employee.get(f"{base}/timesheet/run", RANGE).status_code == 403
