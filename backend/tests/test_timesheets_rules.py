"""J-02-T05 — a day has 24 hours (a 25 h day is refused), entries in locked periods are refused,
closed projects take no new time."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.projects.models import ProjectStatus
from numo9.projects.rules import ProjectClosed
from numo9.tenancy.context import org_context
from numo9.timesheets.models import TimeEntryStatus, TimesheetError
from tests.project_helpers import project
from tests.timesheet_helpers import MONDAY, books, entry

pytestmark = pytest.mark.django_db

TUESDAY = MONDAY + dt.timedelta(days=1)


@pytest.fixture
def ctx() -> dict[str, Any]:
    ctx = books()
    ctx["fit"] = project(ctx["org"], "FIT-07", "Store fit-out")
    return ctx


def lock(ctx: dict[str, Any], day: dt.date, module: str = "gl") -> None:
    with org_context(ctx["org"]):
        LockDate(organisation=ctx["org"], module=module, level="everyone", date=day).save()


def test_a_25_hour_day_is_refused(ctx: dict[str, Any]) -> None:
    entry(ctx["alex"], ctx["reno"], TUESDAY, 13 * 60)
    entry(ctx["alex"], ctx["fit"], TUESDAY, 11 * 60)  # exactly 24:00 is fine
    with pytest.raises(TimesheetError) as refused:
        entry(ctx["alex"], ctx["fit"], TUESDAY, 60)
    error = refused.value.error_dict["minutes"][0]
    assert error.code == "timesheets.entry.day_cap"
    assert "Tuesday, Nov 24 would reach 25:00" in error.message
    # Another person, or another day, is unaffected.
    entry(ctx["jo"], ctx["fit"], TUESDAY, 60)
    entry(ctx["alex"], ctx["fit"], MONDAY, 60)


def test_raising_an_entry_past_the_day_is_refused(ctx: dict[str, Any]) -> None:
    first = entry(ctx["alex"], ctx["reno"], TUESDAY, 20 * 60)
    second = entry(ctx["alex"], ctx["fit"], TUESDAY, 4 * 60)
    with org_context(ctx["org"]):
        second.minutes = 5 * 60
        with pytest.raises(TimesheetError, match="25:00"):
            second.save()
        first.minutes = 19 * 60  # lowering is always fine
        first.save()
        second.save()  # now 19 + 5 = 24


def test_deleted_entries_and_running_timers_dont_count(ctx: dict[str, Any]) -> None:
    from django.utils import timezone

    gone = entry(ctx["alex"], ctx["reno"], TUESDAY, 20 * 60)
    with org_context(ctx["org"]):
        gone.soft_delete()
    entry(ctx["alex"], ctx["reno"], TUESDAY, 23 * 60)
    entry(ctx["alex"], ctx["fit"], TUESDAY, None, timer_started_at=timezone.now())


def test_entries_in_a_locked_period_are_refused(ctx: dict[str, Any]) -> None:
    before = entry(ctx["alex"], ctx["reno"], MONDAY, 60)
    lock(ctx, MONDAY)
    with pytest.raises(LockedPeriod) as refused:
        entry(ctx["alex"], ctx["reno"], MONDAY, 30)
    assert refused.value.violation.module == "gl"
    entry(ctx["alex"], ctx["reno"], TUESDAY, 30)  # after the lock date
    with org_context(ctx["org"]):
        before.minutes = 90
        with pytest.raises(LockedPeriod):
            before.save()
        before.refresh_from_db()
        before.date = TUESDAY  # moving it out of the locked period changes that period too
        with pytest.raises(LockedPeriod):
            before.save()
        before.refresh_from_db()
        with pytest.raises(LockedPeriod):
            before.soft_delete()
        # A status change alone isn't a change of the time.
        before.refresh_from_db()
        before.status = TimeEntryStatus.SUBMITTED
        before.save()


def test_another_modules_lock_doesnt_apply(ctx: dict[str, Any]) -> None:
    lock(ctx, MONDAY, module="ap")
    entry(ctx["alex"], ctx["reno"], MONDAY, 30)


def test_closed_projects_take_no_new_time(ctx: dict[str, Any]) -> None:
    kept = entry(ctx["alex"], ctx["fit"], MONDAY, 60)
    with org_context(ctx["org"]):
        ctx["fit"].status = ProjectStatus.COMPLETED
        ctx["fit"].save()
    with pytest.raises(ProjectClosed) as refused:
        entry(ctx["alex"], ctx["fit"], TUESDAY, 60)
    assert "Reopen the project" in str(refused.value)
    moved = entry(ctx["alex"], ctx["reno"], TUESDAY, 60)
    with org_context(ctx["org"]):
        moved.project = ctx["fit"]
        with pytest.raises(ProjectClosed):
            moved.save()
        kept.notes = "Final walkthrough"  # an entry already on it can still be corrected
        kept.save()
