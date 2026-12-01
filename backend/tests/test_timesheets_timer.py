"""J-02-T04 — timers: one running per person; a second start stops the first; stopping creates
the entry (whole minutes, rounded up); split at midnight; the person's time zone; closed
projects refuse new time."""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from numo9.projects.models import ProjectStatus
from numo9.projects.rules import ProjectClosed
from numo9.tenancy.context import org_context
from numo9.timesheets.models import TimeEntry, TimeEntryStatus, TimesheetError
from numo9.timesheets.timer import (
    discard_timer,
    running_timer,
    start_timer,
    stop_timer,
    timer_state,
)
from tests.project_helpers import project, task
from tests.timesheet_helpers import books

pytestmark = pytest.mark.django_db

TORONTO = ZoneInfo("America/Toronto")


def at(day: int, hour: int, minute: int = 0, second: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, second, tzinfo=TORONTO)


@pytest.fixture
def ctx() -> dict[str, Any]:
    ctx = books()
    ctx["fit"] = project(ctx["org"], "FIT-07", "Store fit-out")
    ctx["visit"] = task(ctx["fit"], "Site visit")
    return ctx


def live(ctx: dict[str, Any]) -> Any:
    with org_context(ctx["org"]):
        return TimeEntry.objects.filter(deleted_at__isnull=True).order_by("date", "pk")


def test_second_start_stops_first(ctx: dict[str, Any]) -> None:
    org, alex = ctx["org"], ctx["alex"]
    first, stopped = start_timer(org, alex, ctx["reno"], now=at(23, 9))
    assert stopped == [] and first.is_running and first.minutes is None
    second, stopped = start_timer(org, alex, ctx["fit"], task=ctx["visit"], now=at(23, 10, 30))
    assert [e.pk for e in stopped] == [first.pk]
    first.refresh_from_db()
    assert not first.is_running and first.minutes == 90 and first.status == TimeEntryStatus.DRAFT
    assert running_timer(org, alex) == second
    with org_context(org):
        assert TimeEntry.objects.filter(timer_started_at__isnull=False).count() == 1


def test_stop_creates_the_entry_in_whole_minutes(ctx: dict[str, Any]) -> None:
    org, alex = ctx["org"], ctx["alex"]
    start_timer(org, alex, ctx["reno"], notes="Tear-out", now=at(24, 8))
    [made] = stop_timer(org, alex, now=at(24, 9, 14, 5))
    assert made.minutes == 75 and made.date == dt.date(2026, 11, 24)  # 74 min 5 s → 75
    assert made.notes == "Tear-out" and made.timer_started_at is None
    start_timer(org, alex, ctx["reno"], now=at(24, 10))
    [short] = stop_timer(org, alex, now=at(24, 10, 0, 10))
    assert short.minutes == 1  # at least one minute
    with pytest.raises(TimesheetError) as refused:
        stop_timer(org, alex, now=at(24, 11))
    assert refused.value.error_dict["timer"][0].code == "timesheets.timer.not_running"


def test_stop_with_adjusted_minutes(ctx: dict[str, Any]) -> None:
    org, alex = ctx["org"], ctx["alex"]
    start_timer(org, alex, ctx["reno"], now=at(23, 18, 5))
    [made] = stop_timer(org, alex, minutes=150, now=at(24, 5, 25))
    assert (made.date, made.minutes) == (dt.date(2026, 11, 23), 150)


def test_overnight_split_at_midnight(ctx: dict[str, Any]) -> None:
    org, alex = ctx["org"], ctx["alex"]
    timer, _ = start_timer(org, alex, ctx["reno"], now=at(23, 18, 5))
    state = timer_state(timer, at(24, 5, 25))
    assert state is not None and state["overnight"] is True
    assert state["days"] == [
        {"date": "2026-11-23", "minutes": 355},
        {"date": "2026-11-24", "minutes": 325},
    ]
    made = stop_timer(org, alex, split=True, now=at(24, 5, 25))
    assert [(e.date.day, e.minutes) for e in made] == [(23, 355), (24, 325)]
    assert all(e.status == TimeEntryStatus.DRAFT and not e.is_running for e in made)


def test_ten_hours_is_overnight_too(ctx: dict[str, Any]) -> None:
    timer, _ = start_timer(ctx["org"], ctx["alex"], ctx["reno"], now=at(23, 7))
    assert timer_state(timer, at(23, 16, 59))["overnight"] is False  # type: ignore[index]
    assert timer_state(timer, at(23, 17))["overnight"] is True  # type: ignore[index]


def test_the_date_is_the_persons_day(ctx: dict[str, Any]) -> None:
    # 01:30 on Nov 24 in Toronto is 22:30 on Nov 23 in Vancouver: the person's day counts.
    timer, _ = start_timer(
        ctx["org"], ctx["alex"], ctx["reno"], time_zone="America/Vancouver", now=at(24, 1, 30)
    )
    assert timer.date == dt.date(2026, 11, 23) and timer.timer_time_zone == "America/Vancouver"
    other, _ = start_timer(ctx["org"], ctx["jo"], ctx["reno"], time_zone="Mars/Base", now=at(24, 1))
    assert other.date == dt.date(2026, 11, 24)  # unknown zone → the organisation's


def test_timers_are_per_person(ctx: dict[str, Any]) -> None:
    start_timer(ctx["org"], ctx["alex"], ctx["reno"], now=at(23, 9))
    start_timer(ctx["org"], ctx["jo"], ctx["reno"], now=at(23, 9))
    assert running_timer(ctx["org"], ctx["alex"]) is not None
    assert running_timer(ctx["org"], ctx["jo"]) is not None


def test_discard(ctx: dict[str, Any]) -> None:
    start_timer(ctx["org"], ctx["alex"], ctx["reno"], now=at(23, 9))
    assert discard_timer(ctx["org"], ctx["alex"]) is True
    assert running_timer(ctx["org"], ctx["alex"]) is None and list(live(ctx)) == []
    assert discard_timer(ctx["org"], ctx["alex"]) is False


def test_completed_project_refuses_a_timer(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        ctx["fit"].status = ProjectStatus.COMPLETED
        ctx["fit"].save()
    with pytest.raises(ProjectClosed):
        start_timer(ctx["org"], ctx["alex"], ctx["fit"], now=at(23, 9))
