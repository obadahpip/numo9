"""N-08-T22 — due-date reminder (last day of February) + "> 5 slips: e-file required" notice.

Acceptance: reminder scheduled (integration: the daily job run every day from Jan 1 to Mar 5,
2027 for an employer with 2026 posted payroll sends the 30 / 14 / 7 / 1-day reminders and the
overdue notice once each, in the app, to the owners, admins and payroll members, with the due
date Monday Mar 1, 2027). Also: nothing once the XML is generated, a missed week sends only the
latest milestone, the beat entry, the deadlines-widget provider, the hub's e-file flag past five
slips of a type.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.conf import settings
from django.test import Client
from freezegun import freeze_time

from numo9.dashboard.deadlines import _providers
from numo9.notifications.models import Notification
from numo9.payroll.posting import post
from numo9.tenancy.context import org_context
from numo9.yearend import reminders
from numo9.yearend.models import SlipType, SlipYearStatus, YearendReminder
from numo9.yearend.reminders import due_milestone, efile_required, run_daily, yearend_deadlines
from tests.payroll_run_helpers import approved_run, chart_org, payroll_team
from tests.yearend_helpers import slip, slip_year

pytestmark = pytest.mark.django_db
D = dt.date


def at(day: dt.date, hour: str = "17:00:00") -> str:
    return f"{day.isoformat()} {hour}"


@pytest.fixture
def ctx() -> dict[str, Any]:
    with freeze_time(at(D(2026, 12, 6)), tick=True):
        org = chart_org()
        org.time_zone = "America/Toronto"
        org.save()
        team = payroll_team(org)
        post(approved_run(org, team), team["dana"])
    return {"org": org, "team": team}


def milestones(org: Any) -> tuple[int, ...]:
    with org_context(org):
        return tuple(
            YearendReminder.objects.filter(tax_year=2026)
            .order_by("-milestone")
            .values_list("milestone", flat=True)
        )


def test_reminders_once_per_milestone(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    sent: list[tuple[str, tuple[int, ...]]] = []
    day = D(2027, 1, 1)
    while day <= D(2027, 3, 5):
        with freeze_time(at(day)):
            run_daily()
        found = milestones(org)
        if not sent or sent[-1][1] != found:
            sent.append((day.isoformat(), found))
        day += dt.timedelta(days=1)
    assert sent == [
        ("2027-01-01", ()),
        ("2027-01-30", (30,)),
        ("2027-02-15", (30, 14)),
        ("2027-02-22", (30, 14, 7)),
        ("2027-02-28", (30, 14, 7, 1)),
        ("2027-03-02", (30, 14, 7, 1, 0)),
    ]
    with org_context(org):
        notes = list(
            Notification.objects.filter(
                organisation=org, title_key__startswith="notifications.yearend"
            )
            .order_by("id")
            .values_list("recipient__name", "title_key")
        )
        first = (
            Notification.objects.filter(title_key="notifications.yearend.due")
            .order_by("id")
            .first()
        )
    people = ["Dana Lee", "Omar Haddad", "Sam Patel", "Noor Ali"]
    assert notes == [
        *[(p, "notifications.yearend.due") for p in people] * 4,
        *[(p, "notifications.yearend.overdue") for p in people],
    ]
    assert first is not None and first.link == f"/o/{org.public_id}/payroll/year-end"
    assert first.body_params["due_date"] == "2027-03-01" and first.body_params["days"] == 30


def test_missed_days_generated_year_and_counts(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    with freeze_time(at(D(2027, 2, 23))):  # nothing ran before: only the 7-day reminder
        counts = run_daily()
    assert counts["reminder_7"] == 1 and counts["reminder_30"] == 0 and counts["checked"] == 1
    assert milestones(org) == (7,)
    year = slip_year(org)
    with org_context(org):
        year.transition(SlipYearStatus.REVIEWED)
        year.transition(SlipYearStatus.GENERATED)
    with freeze_time(at(D(2027, 2, 28))):
        assert run_daily()["reminder_1"] == 0  # generated: nothing more to remind
    assert milestones(org) == (7,)
    with freeze_time(at(D(2027, 4, 2))):
        assert sum(v for k, v in run_daily().items() if k.startswith("reminder_")) == 0
    assert due_milestone(2026, D(2027, 1, 29)) is None
    assert due_milestone(2026, D(2027, 1, 30)) == 30
    assert due_milestone(2026, D(2027, 3, 2)) == 0


def test_deadlines_provider_and_beat_entry(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    assert _providers[reminders.DEADLINE_TYPE] is yearend_deadlines
    [deadline] = yearend_deadlines(org, D(2027, 2, 20))
    assert deadline.due_date == D(2027, 3, 1) and deadline.status == "due_soon"
    assert deadline.label == "Year-end slips 2026 (T4, T4A, T5)"
    assert deadline.href == f"/o/{org.public_id}/payroll/year-end"
    assert yearend_deadlines(org, D(2027, 1, 10))[0].status == "upcoming"
    assert yearend_deadlines(org, D(2027, 3, 3))[0].status == "overdue"
    entry = settings.CELERY_BEAT_SCHEDULE[reminders.JOB]
    assert entry["task"] == "numo9.yearend.daily"


def test_efile_notice_past_five_slips(ctx: dict[str, Any]) -> None:
    from numo9.contacts.models import Contact
    from tests.journal_helpers import people

    org = ctx["org"]
    assert not efile_required(5) and efile_required(6)
    year = slip_year(org)
    with org_context(org):
        suppliers = [
            Contact.objects.create(
                organisation=org, display_name=f"Supplier {i}", roles=["supplier"]
            )
            for i in range(6)
        ]
    for i, contact in enumerate(suppliers):
        slip(year, slip_type=SlipType.T4A, contact=contact, boxes={"048": f"{1000 + i}.00"})
    client = Client()
    client.force_login(people(org)["owner"])
    overview = client.get(f"/api/v1/o/{org.public_id}/payroll/year-end/2026").json()
    assert overview["types"]["t4a"]["efile_required"] is True
    assert overview["types"]["t4"]["efile_required"] is False
