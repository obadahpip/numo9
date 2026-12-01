"""J-02-T02 — TimeEntry: the constraint minutes > 0 (and at most a day), one running timer per
person, a task of the entry's project, rates never negative, approved content locked."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.timesheets.models import TimeEntry, TimeEntryStatus, TimesheetError
from tests.project_helpers import project, task
from tests.timesheet_helpers import MONDAY, books, entry

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    return books()


def raw_insert(ctx: dict[str, Any], **fields: Any) -> None:
    """Insert bypassing the model's rules: the database check alone must refuse it."""
    values = {
        "organisation": ctx["org"],
        "user": ctx["alex"],
        "project": ctx["reno"],
        "date": MONDAY,
        "minutes": 60,
        **fields,
    }
    with org_context(ctx["org"]), transaction.atomic():
        TimeEntry.objects.bulk_create([TimeEntry(**values)])


def test_an_entry_is_saved_with_its_defaults(ctx: dict[str, Any]) -> None:
    made = entry(ctx["alex"], ctx["reno"], minutes=90, notes="  Tear-out  ")
    assert made.status == TimeEntryStatus.DRAFT and made.billable is True
    assert made.notes == "Tear-out" and made.duration_text() == "1:30"
    assert made.hours == Decimal("1.5") and made.organisation_id == ctx["org"].pk


@pytest.mark.parametrize("minutes", [0, -5])
def test_minutes_must_be_above_zero(ctx: dict[str, Any], minutes: int) -> None:
    with pytest.raises(TimesheetError) as refused:
        entry(ctx["alex"], ctx["reno"], minutes=minutes)
    assert refused.value.error_dict["minutes"][0].code == "timesheets.entry.minutes_positive"


def test_database_refuses_zero_minutes(ctx: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError, match="timesheets_entry_minutes_positive"):
        raw_insert(ctx, minutes=0)


def test_an_entry_is_at_most_a_day(ctx: dict[str, Any]) -> None:
    with pytest.raises(TimesheetError):
        entry(ctx["alex"], ctx["reno"], minutes=24 * 60 + 1)
    with pytest.raises(IntegrityError, match="timesheets_entry_minutes_at_most_a_day"):
        raw_insert(ctx, minutes=24 * 60 + 1)


def test_no_minutes_only_for_a_running_timer(ctx: dict[str, Any]) -> None:
    with pytest.raises(TimesheetError) as refused:
        entry(ctx["alex"], ctx["reno"], minutes=None)
    assert refused.value.error_dict["minutes"][0].code == "timesheets.entry.minutes_required"
    with pytest.raises(IntegrityError, match="timesheets_entry_minutes_or_running_timer"):
        raw_insert(ctx, minutes=None)
    running = entry(ctx["alex"], ctx["reno"], minutes=None, timer_started_at=timezone.now())
    assert running.is_running and running.duration_text() == "—"


def test_one_running_timer_per_person(ctx: dict[str, Any]) -> None:
    entry(ctx["alex"], ctx["reno"], minutes=None, timer_started_at=timezone.now())
    with pytest.raises(IntegrityError, match="timesheets_entry_one_running_timer"):
        raw_insert(ctx, minutes=None, timer_started_at=timezone.now())
    # Someone else's timer is fine.
    entry(ctx["jo"], ctx["reno"], minutes=None, timer_started_at=timezone.now())


def test_the_task_belongs_to_the_project(ctx: dict[str, Any]) -> None:
    other = project(ctx["org"], "FIT-07", "Store fit-out")
    visit = task(other, "Site visit")
    with pytest.raises(TimesheetError) as refused:
        entry(ctx["alex"], ctx["reno"], task=visit)
    assert refused.value.error_dict["task"][0].code == "timesheets.entry.task_project"
    assert entry(ctx["alex"], other, task=visit).task == visit


def test_rates_are_never_negative(ctx: dict[str, Any]) -> None:
    with pytest.raises(TimesheetError):
        entry(ctx["alex"], ctx["reno"], rate=Decimal("-1"))
    with pytest.raises(IntegrityError, match="timesheets_entry_rates_not_negative"):
        raw_insert(ctx, cost_rate=Decimal("-1"))


def test_approved_content_is_locked(ctx: dict[str, Any]) -> None:
    made = entry(ctx["alex"], ctx["reno"], minutes=60)
    with org_context(ctx["org"]):
        made.status = TimeEntryStatus.APPROVED
        made.save()
        made.minutes = 120
        with pytest.raises(TimesheetError) as refused:
            made.save()
        assert refused.value.error_dict["status"][0].code == "timesheets.entry.approved_locked"
        made.refresh_from_db()
        made.date = MONDAY + dt.timedelta(days=1)
        with pytest.raises(TimesheetError):
            made.save()
        made.refresh_from_db()
        made.status = TimeEntryStatus.DRAFT  # unapprove: a status change alone is allowed
        made.save()
        made.minutes = 120
        made.save()
        assert TimeEntry.objects.get(pk=made.pk).minutes == 120


def test_status_must_be_known(ctx: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError, match="timesheets_entry_status_valid"):
        raw_insert(ctx, status="paid")
