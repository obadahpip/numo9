"""J-02-T11 — overnight timer guard: the beat job notifies a timer running 10 hours once (A-07
notification, A-08 platform job); a repeat run, a stopped timer or a short one sends nothing."""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.conf import settings
from django.utils import timezone

from numo9.notifications.models import Notification
from numo9.notifications.texts import render
from numo9.tenancy.context import org_context
from numo9.timesheets import tasks
from numo9.timesheets.reminders import remind_long_timers
from numo9.timesheets.timer import start_timer, stop_timer
from tests.timesheet_helpers import books

pytestmark = pytest.mark.django_db

TORONTO = ZoneInfo("America/Toronto")
START = dt.datetime(2026, 11, 23, 18, 5, tzinfo=TORONTO)


@pytest.fixture
def ctx() -> dict[str, Any]:
    return books()


def told(ctx: dict[str, Any], who: str) -> list[Notification]:
    with org_context(ctx["org"]):
        return list(Notification.objects.filter(recipient=ctx[who]).order_by("pk"))


def test_notification_sent_once(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    timer, _ = start_timer(org, ctx["alex"], ctx["reno"], now=START)
    start_timer(org, ctx["jo"], ctx["reno"], now=START + dt.timedelta(hours=3))
    assert remind_long_timers(START + dt.timedelta(hours=9, minutes=59)) == 0
    assert remind_long_timers(START + dt.timedelta(hours=10, minutes=2)) == 1
    [note] = told(ctx, "alex")
    assert note.title_key == "notifications.timesheets.timer.long_running"
    assert note.category == "reminders"
    assert note.link == f"/o/{org.public_id}/projects/timesheets"
    assert note.body_params == {"project": "RENO-24", "hours": "10", "started": "2026-11-23 18:05"}
    title, body = render(note.title_key, note.body_params)
    assert title == "Your timer on RENO-24 is still running"
    assert "running for 10 hours since 2026-11-23 18:05" in body
    # Sent once: later runs don't repeat it…
    assert remind_long_timers(START + dt.timedelta(hours=11)) == 0
    assert remind_long_timers(START + dt.timedelta(hours=20)) == 1  # (Jo's, at her 17th hour)
    assert len(told(ctx, "alex")) == 1 and len(told(ctx, "jo")) == 1
    timer.refresh_from_db()
    assert timer.timer_reminded_at is not None


def test_a_stopped_timer_gets_nothing_and_a_new_timer_its_own(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    start_timer(org, ctx["alex"], ctx["reno"], now=START)
    stop_timer(org, ctx["alex"], now=START + dt.timedelta(hours=2))
    assert remind_long_timers(START + dt.timedelta(hours=12)) == 0
    start_timer(org, ctx["alex"], ctx["reno"], now=START + dt.timedelta(hours=13))
    assert remind_long_timers(START + dt.timedelta(hours=23, minutes=30)) == 1
    assert len(told(ctx, "alex")) == 1


def test_the_beat_job_runs_it(ctx: dict[str, Any]) -> None:
    start_timer(ctx["org"], ctx["alex"], ctx["reno"], now=timezone.now() - dt.timedelta(hours=11))
    assert tasks.timer_reminders.run() == 1
    assert tasks.timer_reminders.run() == 0
    schedule = settings.CELERY_BEAT_SCHEDULE["numo9.timesheets.timer_reminders"]
    assert schedule["task"] == "numo9.timesheets.timer_reminders"
