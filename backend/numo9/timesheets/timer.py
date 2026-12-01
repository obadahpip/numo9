"""Timers (J-02-T04): start and stop; one running timer per person in an organisation.

A running timer **is** a draft time entry without minutes whose ``timer_started_at`` is set (the
model's partial unique index allows one per person and organisation). Its date is the start's
calendar day in the person's time zone (``timer_time_zone``: the browser's, else the
organisation's) — the edge case "time zone of user vs org".

- ``start_timer(organisation, user, project, …)`` — **a second start stops the first**: under a
  row lock the running timer (if any) is stopped — its time kept as a draft entry, split at
  midnight so it never becomes a day longer than 24 h — and the new one starts. A completed or
  archived project refuses new time (J-01-T06, ``assert_accepts_cost``);
- ``stop_timer(organisation, user, minutes=None, split=False)`` — **stopping creates the entry**:
  the elapsed time in whole minutes (rounded up, at least one) — or ``minutes`` when the person
  adjusted it — and the timer fields cleared. ``split=True`` cuts a timer that ran past midnight
  into one entry per day (the overnight prompt, J-02-T09/T11);
- ``discard_timer`` drops a running timer without keeping its time;
- ``timer_state(entry, now)`` — what the chip shows: start, elapsed seconds, the days it covers and
  whether to prompt (``overnight``: past midnight or 10 hours and more).

Each change is audited (the entry's field diffs) and runs in the organisation's tenant context.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import TimeEntry, TimeEntryStatus, TimesheetError
from .rates import apply_rates

#: A timer running this long asks to be stopped or adjusted (J-02-T11 reminds once).
OVERNIGHT_HOURS = 10


def zone_of(organisation: Any, name: str = "") -> ZoneInfo:
    """The person's time zone ``name`` when valid, else the organisation's."""
    for candidate in (name, getattr(organisation, "time_zone", ""), "America/Toronto"):
        if candidate:
            try:
                return ZoneInfo(candidate)
            except (ZoneInfoNotFoundError, ValueError):
                continue
    return ZoneInfo("UTC")  # pragma: no cover — America/Toronto always exists


def running_timer(organisation: Any, user: Any, *, lock: bool = False) -> TimeEntry | None:
    rows = TimeEntry._base_manager.filter(
        organisation=organisation,
        user=user,
        timer_started_at__isnull=False,
        deleted_at__isnull=True,
    )
    if lock:
        rows = rows.select_for_update()
    found: TimeEntry | None = rows.first()
    return found


def elapsed_minutes(started: dt.datetime, now: dt.datetime) -> int:
    """Whole minutes from ``started`` to ``now``, rounded up, at least one."""
    seconds = max(0.0, (now - started).total_seconds())
    return max(1, math.ceil(seconds / 60))


def day_chunks(started: dt.datetime, now: dt.datetime, zone: ZoneInfo) -> list[tuple[dt.date, int]]:
    """The minutes of ``started`` … ``now`` on each local day (split at local midnight)."""
    chunks: list[tuple[dt.date, int]] = []
    cursor = started.astimezone(zone)
    end = now.astimezone(zone)
    while True:
        midnight = dt.datetime.combine(
            cursor.date() + dt.timedelta(days=1), dt.time(0), tzinfo=zone
        )
        if end <= midnight:
            chunks.append((cursor.date(), elapsed_minutes(cursor, end)))
            return chunks
        minutes = math.ceil((midnight - cursor).total_seconds() / 60)
        if minutes > 0:
            chunks.append((cursor.date(), minutes))
        cursor = midnight


def timer_state(entry: TimeEntry | None, now: dt.datetime | None = None) -> dict[str, Any] | None:
    """The running timer for the chip and the overnight prompt (module docstring)."""
    if entry is None or entry.timer_started_at is None:
        return None
    moment = now or timezone.now()
    zone = zone_of(entry.organisation, entry.timer_time_zone)
    started = entry.timer_started_at
    elapsed = max(0, int((moment - started).total_seconds()))
    days = day_chunks(started, moment, zone)
    task = entry.task if entry.task_id is not None else None
    return {
        "id": str(entry.public_id),
        "started_at": started.isoformat(),
        "elapsed_seconds": elapsed,
        "date": entry.date.isoformat(),
        "time_zone": str(zone),
        "project": {
            "id": str(entry.project.public_id),
            "code": entry.project.code,
            "name": entry.project.name,
        },
        "task": None if task is None else {"id": str(task.public_id), "name": task.name},
        "billable": entry.billable,
        "notes": entry.notes,
        "days": [{"date": day.isoformat(), "minutes": minutes} for day, minutes in days],
        "overnight": len(days) > 1 or elapsed >= OVERNIGHT_HOURS * 3600,
    }


def _stop_locked(
    entry: TimeEntry,
    now: dt.datetime,
    minutes: int | None,
    split: bool,
) -> list[TimeEntry]:
    started = entry.timer_started_at
    if started is None:  # pragma: no cover — running_timer() only finds running ones
        raise TimesheetError.on("timer", _("No timer is running."), "timesheets.timer.not_running")
    zone = zone_of(entry.organisation, entry.timer_time_zone)
    if minutes is not None:
        if minutes <= 0:
            raise TimesheetError.on(
                "minutes",
                _("Enter a time above zero, or discard the timer."),
                "timesheets.timer.minutes_positive",
            )
        chunks = [(entry.date, minutes)]
    elif split:
        chunks = day_chunks(started, now, zone)
    else:
        chunks = [(entry.date, elapsed_minutes(started, now))]
    first_day, first_minutes = chunks[0]
    entry.date, entry.minutes = first_day, first_minutes
    entry.timer_started_at = None
    apply_rates(entry)
    entry.save()
    made = [entry]
    for day, part in chunks[1:]:
        extra = TimeEntry(
            organisation=entry.organisation,
            user=entry.user,
            project=entry.project,
            task=entry.task,
            date=day,
            minutes=part,
            billable=entry.billable,
            notes=entry.notes,
            timer_time_zone=entry.timer_time_zone,
            created_by=entry.created_by,
        )
        apply_rates(extra)
        extra.save()
        made.append(extra)
    return made


def stop_timer(
    organisation: Any,
    user: Any,
    *,
    minutes: int | None = None,
    split: bool = False,
    now: dt.datetime | None = None,
) -> list[TimeEntry]:
    """Stop the person's running timer: the entry (or entries, split) it becomes."""
    moment = now or timezone.now()
    with org_context(organisation), transaction.atomic():
        entry = running_timer(organisation, user, lock=True)
        if entry is None:
            raise TimesheetError.on(
                "timer", _("No timer is running."), "timesheets.timer.not_running"
            )
        return _stop_locked(entry, moment, minutes, split)


def start_timer(
    organisation: Any,
    user: Any,
    project: Any,
    *,
    task: Any = None,
    billable: bool = True,
    notes: str = "",
    time_zone: str = "",
    now: dt.datetime | None = None,
    actor: Any = None,
) -> tuple[TimeEntry, list[TimeEntry]]:
    """Start a timer; a running one is stopped first. Returns (the timer, the stopped entries)."""
    from numo9.projects.rules import assert_accepts_cost

    moment = now or timezone.now()
    zone = zone_of(organisation, time_zone)
    with org_context(organisation), transaction.atomic():
        assert_accepts_cost(project)
        stopped: list[TimeEntry] = []
        previous = running_timer(organisation, user, lock=True)
        if previous is not None:
            stopped = _stop_locked(previous, moment, None, split=True)
        timer = TimeEntry(
            organisation=organisation,
            user=user,
            project=project,
            task=task,
            date=moment.astimezone(zone).date(),
            minutes=None,
            billable=billable,
            notes=notes,
            status=TimeEntryStatus.DRAFT,
            timer_started_at=moment,
            timer_time_zone=str(zone) if time_zone else "",
            created_by=actor if actor is not None else user,
        )
        apply_rates(timer)
        timer.save()
        return timer, stopped


def discard_timer(organisation: Any, user: Any) -> bool:
    """Drop the running timer without keeping its time; False when none runs."""
    with org_context(organisation), transaction.atomic():
        entry = running_timer(organisation, user, lock=True)
        if entry is None:
            return False
        entry.soft_delete()
        return True
