"""N-13-T09 — statutory holidays in a pay run: run population adds the stat holiday and premium
lines, the run panel's data.

Acceptance: a run with Labour Day shows the stat pay lines (integration: two posted runs give the
Ontario 4-week window, the third run's line gets "Statutory holiday pay · Labour Day" 180.00).
Also: absent the day before → not eligible, no line, reason; hours worked → premium + holiday pay;
salaried → in the salary, no line; pending before the first day after; province without a rule;
missing calendar named; vacation pay counts the holiday pay; recalculation never doubles; the
panel (holidays with provinces, rows, totals, unconfirmed rule).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.holidays import payrun
from numo9.holidays.models import HolidayAttendance
from numo9.payroll.approvals import approve, submit_for_approval
from numo9.payroll.models import PayBasis, PayItemKind, PayRunLine
from numo9.payroll.population import create_regular_run
from numo9.payroll.posting import post
from numo9.payroll.runs import calculate
from numo9.tenancy.context import org_context
from tests.leave_helpers import policy
from tests.payroll_run_helpers import chart_org, employee, payroll_team, schedule

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date
#: Bi-weekly periods (anchor Sun 2026-01-04): Aug 2–15, Aug 16–29, Aug 30 – Sep 12 (Labour Day
#: Mon Sep 7).
AUG_2, AUG_16, AUG_30 = d(2026, 8, 2), d(2026, 8, 16), d(2026, 8, 30)
LABOUR_DAY = d(2026, 9, 7)


def period(start: dt.date) -> tuple[dt.date, dt.date]:
    return start, start + dt.timedelta(days=13)


@pytest.fixture(autouse=True)
def known_attendance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(payrun, "today", lambda: d(2026, 9, 14))


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    sched = schedule(org)
    hourly = {
        "pay_basis": PayBasis.HOURLY,
        "hourly_rate": D("24.00"),
        "hours_per_period": D("75"),
    }
    people = {
        "priya": employee(org, sched, "Priya", "Nair", **hourly),
        "arjun": employee(org, sched, "Arjun", "Mehta", **hourly),
        "maya": employee(org, sched, "Maya", "Chen", **hourly),
        "omar": employee(org, sched, "Omar", "Haddad"),  # salaried
    }
    for start in (AUG_2, AUG_16):  # the history the Ontario window reads
        posted = create_regular_run(sched, *period(start), user=team["dana"])
        posted = calculate(posted, team["dana"])
        posted = approve(submit_for_approval(posted, team["dana"]), team["omar"])
        post(posted, team["dana"])
    return {"org": org, "team": team, "schedule": sched, **people}


def lines(pay_run: Any) -> dict[str, PayRunLine]:
    with org_context(pay_run.organisation):
        return {row.worker.legal_first_name: row for row in pay_run.lines.select_related("worker")}


def holiday_items(row: PayRunLine) -> list[tuple[str, str, Decimal]]:
    with org_context(row.organisation):
        return [
            (i.code, i.description, i.amount)
            for i in row.items.filter(
                kind=PayItemKind.EARNING, code__in=("stat_holiday_pay", "holiday_premium")
            ).order_by("sort")
        ]


def attendance(ctx: dict[str, Any], pay_run: Any, who: str, **fields: Any) -> None:
    with org_context(ctx["org"]):
        row = HolidayAttendance(
            organisation=ctx["org"], run=pay_run, worker=ctx[who], holiday=LABOUR_DAY, **fields
        )
        row.full_clean(exclude=["organisation", "run", "worker"])
        row.save()


def test_run_with_labour_day_shows_stat_pay_lines(ctx: dict[str, Any]) -> None:
    pay_run = create_regular_run(ctx["schedule"], *period(AUG_30), user=ctx["team"]["dana"])
    attendance(ctx, pay_run, "arjun", absent_days=["2026-09-04"])
    attendance(ctx, pay_run, "maya", hours_worked=D("6"))
    pay_run = calculate(pay_run, ctx["team"]["dana"])
    found = lines(pay_run)
    # Ontario: 4 weeks before the holiday's week (Aug 9 – Sep 5) = 900.01 + 1,800.00 + 899.99
    assert holiday_items(found["Priya"]) == [
        ("stat_holiday_pay", "Statutory holiday pay · Labour Day", D("180.00"))
    ]
    assert found["Priya"].gross == D("1980.00")
    # absent without reason on Fri Sep 4, the last scheduled day before: no holiday pay
    assert holiday_items(found["Arjun"]) == []
    # 6 h on the holiday × 24.00 × 1.5 = 216.00, plus the holiday pay
    assert holiday_items(found["Maya"]) == [
        ("stat_holiday_pay", "Statutory holiday pay · Labour Day", D("180.00")),
        ("holiday_premium", "Holiday premium", D("216.00")),
    ]
    # salaried: the salary pays the day off
    assert holiday_items(found["Omar"]) == []

    with org_context(ctx["org"]):
        panel = payrun.stat_holiday_panel(pay_run)
    assert panel["holidays"] == [
        {
            "date": "2026-09-07",
            "observed_on": "2026-09-07",
            "name": "Labour Day",
            "code": "labour_day",
            "provinces": ["ON"],
        }
    ]
    rows = {r["worker"]["name"]: r for r in panel["rows"]}
    assert rows["Priya Nair"]["formula"] == "3,600.00 ÷ 20 = 180.00"
    assert rows["Priya Nair"]["status"] == "eligible"
    assert rows["Arjun Mehta"]["status"] == "not_eligible"
    assert [r["code"] for r in rows["Arjun Mehta"]["reasons"]] == ["holidays.statpay.absent_before"]
    assert rows["Arjun Mehta"]["holiday_pay"] == "0.00"
    assert (rows["Maya Chen"]["hours_worked"], rows["Maya Chen"]["premium"]) == ("6.00", "216.00")
    assert rows["Omar Haddad"]["in_salary"] and rows["Omar Haddad"]["holiday_pay"] == "0.00"
    assert panel["eligible"] == 3
    assert panel["totals"]["holiday_pay"] == "360.00"
    assert panel["totals"]["premium"] == "216.00"
    assert panel["unconfirmed"] == ["ON"]  # seeded, not yet confirmed by the client
    assert panel["missing_calendars"] == [] and panel["no_rule"] == []

    # recalculation replaces the generated lines
    pay_run = calculate(pay_run, ctx["team"]["dana"])
    assert len(holiday_items(lines(pay_run)["Maya"])) == 2


def test_pending_before_the_first_day_after(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(payrun, "today", lambda: LABOUR_DAY)
    pay_run = calculate(create_regular_run(ctx["schedule"], *period(AUG_30)))
    assert holiday_items(lines(pay_run)["Priya"]) == []
    with org_context(ctx["org"]):
        rows = payrun.stat_holiday_panel(pay_run)["rows"]
    assert {r["status"] for r in rows} == {"pending"}


def test_vacation_pay_counts_the_holiday_pay(ctx: dict[str, Any]) -> None:
    from numo9.leave.models import VacationPayMode

    policy(ctx["org"], vacation_pay_mode=VacationPayMode.EACH_PERIOD)
    pay_run = calculate(create_regular_run(ctx["schedule"], *period(AUG_30)))
    priya = lines(pay_run)["Priya"]
    with org_context(ctx["org"]):
        vac = priya.items.get(code="vacation_pay")
    assert vac.amount == D("79.20")  # 4 % × (1,800.00 + 180.00)


def test_no_rule_province_and_missing_calendar(ctx: dict[str, Any]) -> None:
    from tests.people_helpers import worker

    with org_context(ctx["org"]):
        nb = worker(
            ctx["org"],
            legal_first_name="Ella",
            legal_last_name="Roy",
            email="ella@mapleandpine.ca",
            province_of_employment="NB",
            status="active",
        )
    from tests.payroll_run_helpers import worker_pay

    worker_pay(
        ctx["org"],
        nb,
        ctx["schedule"],
        pay_basis=PayBasis.HOURLY,
        hourly_rate=D("20"),
        hours_per_period=D("75"),
    )
    pay_run = calculate(create_regular_run(ctx["schedule"], *period(AUG_30)))
    assert holiday_items(lines(pay_run)["Ella"]) == []
    with org_context(ctx["org"]):
        panel = payrun.stat_holiday_panel(pay_run)
    assert panel["no_rule"] == ["NB"]
    ella = [r for r in panel["rows"] if r["province"] == "NB"]
    assert [r["status"] for r in ella] == ["no_rule"]
    assert ella[0]["reasons"][0]["code"] == "holidays.statpay.no_rule"

    later = create_regular_run(ctx["schedule"], d(2028, 8, 27), d(2028, 9, 9))
    later = calculate(later)
    with org_context(ctx["org"]):
        panel = payrun.stat_holiday_panel(later)
    assert {"jurisdiction": "ON", "year": 2028} in panel["missing_calendars"]
    assert panel["rows"] == []


def test_earning_kinds_map_codes() -> None:
    assert payrun.earning_kind("salary") == "regular"
    assert payrun.earning_kind("double_time") == "overtime"
    assert payrun.earning_kind("bonus") == "other"
