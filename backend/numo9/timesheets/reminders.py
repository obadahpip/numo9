"""Overnight timer guard (J-02-T11): a timer left running 10 hours is pointed out once.

``remind_long_timers(now)`` — the beat job ``numo9.timesheets.timer_reminders`` (every 15
minutes): every running timer started 10 hours or more before ``now`` whose reminder isn't sent
yet gets one notification to its person (``timesheets.timer.long_running``, category reminders:
in-app, and email when the person allows it). The link opens the timesheet, where the chip's stop
asks to split at midnight, adjust or keep the time.

**Sent once.** Each timer is taken under a row lock (``skip_locked``: two workers never take the
same one) and ``timer_reminded_at`` is set in the same transaction as the notification, so a
repeat run, an overlapping worker or a restart never sends it twice. A timer stopped (or
discarded) before the job runs gets nothing; a new timer gets its own reminder.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import TimeEntry
from .timer import OVERNIGHT_HOURS, zone_of

JOB = "numo9.timesheets.timer_reminders"
EVENT = "timesheets.timer.long_running"


def due_timers(now: dt.datetime) -> Any:
    return TimeEntry._base_manager.filter(
        timer_started_at__isnull=False,
        timer_started_at__lte=now - dt.timedelta(hours=OVERNIGHT_HOURS),
        timer_reminded_at__isnull=True,
        deleted_at__isnull=True,
    )


def _remind(pk: int, now: dt.datetime) -> bool:
    from numo9.notifications.services import notify

    with transaction.atomic():
        entry = (
            due_timers(now)
            .select_for_update(skip_locked=True)
            .select_related("organisation", "project", "user")
            .filter(pk=pk)
            .first()
        )
        if entry is None or entry.timer_started_at is None:
            return False  # stopped meanwhile, or another worker has it
        organisation = entry.organisation
        with org_context(organisation):
            entry.timer_reminded_at = now
            entry.save(update_fields=["timer_reminded_at", "updated_at"])
            started = entry.timer_started_at.astimezone(
                zone_of(organisation, entry.timer_time_zone)
            )
            hours = int((now - entry.timer_started_at).total_seconds() // 3600)
            notify(
                EVENT,
                [entry.user],
                organisation=organisation,
                params={
                    "project": entry.project.code,
                    "hours": str(hours),
                    "started": started.strftime("%Y-%m-%d %H:%M"),
                },
                link=f"/o/{organisation.public_id}/projects/timesheets",
            )
    return True


def remind_long_timers(now: dt.datetime | None = None) -> int:
    """Remind the people whose timer has run 10 hours (module docstring); how many were sent."""
    moment = now or timezone.now()
    sent = 0
    for pk in list(due_timers(moment).order_by("pk").values_list("pk", flat=True)):
        sent += int(_remind(pk, moment))
    return sent
