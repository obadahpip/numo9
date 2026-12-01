"""Time entry rules (J-02-T05): a day has 24 hours; locked periods take no time.

Run by ``TimeEntry.save`` (so every path — the grid, timers, the API, imports — meets them):

- **daily cap** — a person's live time entries on one day (running timers aside) total at most
  24 h (1,440 minutes) in an organisation: an entry that would pass it is refused
  (``timesheets.entry.day_cap``), naming the day and the total it would reach. Concurrent saves
  for the same person and day are serialised by a transaction-level advisory lock, so two tabs
  can't each add 13 h;
- **lock dates** (A-05) — an entry dated on or before the general-ledger lock date is refused when
  it is created, when its content changes (old and new date) or when it is deleted
  (``lock.violation``, 409: the lock is named). Time feeds the project P&L (time at cost) and is
  invoiced (J-03), so the GL lock applies — advisers pass an advisers-only lock as for postings.
  Status changes alone (submit, approve, reject) aren't changes of the time and pass;
- **closed projects** (J-01-T06) — a completed or archived project takes no new time
  (``projects.rules.assert_accepts_cost``): a new entry or one moved to such a project is refused
  with the reopen hint.
"""

from __future__ import annotations

from typing import Any

from django.db import connection
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from .models import CONTENT_FIELDS, DAY_MINUTES, TimeEntry, TimesheetError

LOCK_NAMESPACE = 7202  # "J-02": pg_advisory_xact_lock(namespace, key) per person and day


def content_changed(entry: TimeEntry, stored: dict[str, Any] | None) -> bool:
    if stored is None:
        return True
    return any(stored.get(field) != getattr(entry, field) for field in CONTENT_FIELDS)


def hhmm(minutes: int) -> str:
    return f"{minutes // 60}:{minutes % 60:02d}"


def _serialise_day(entry: TimeEntry) -> None:
    key = hash((entry.organisation_id, entry.user_id, entry.date.toordinal())) & 0x7FFFFFFF
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_NAMESPACE, key])


def day_total(entry: TimeEntry) -> int:
    """Minutes of the person's other live entries on the entry's day."""
    from django.db.models import Sum

    others = TimeEntry._base_manager.filter(
        organisation_id=entry.organisation_id,
        user_id=entry.user_id,
        date=entry.date,
        deleted_at__isnull=True,
        minutes__isnull=False,
    )
    if entry.pk is not None:
        others = others.exclude(pk=entry.pk)
    total: int = others.aggregate(total=Sum("minutes"))["total"] or 0
    return total


def assert_day_cap(entry: TimeEntry) -> None:
    """Refuse an entry that takes the person's day past 24 h (module docstring)."""
    if entry.minutes is None or entry.deleted_at is not None:
        return
    _serialise_day(entry)
    total = day_total(entry) + entry.minutes
    if total > DAY_MINUTES:
        raise TimesheetError.on(
            "minutes",
            _("%(day)s would reach %(total)s — a day has 24 hours. %(free)s is left on that day.")
            % {
                "day": date_format(entry.date, "l, M j"),
                "total": hhmm(total),
                "free": hhmm(max(0, DAY_MINUTES - (total - entry.minutes))),
            },
            "timesheets.entry.day_cap",
        )


def assert_project_open(entry: TimeEntry, stored: dict[str, Any] | None) -> None:
    from numo9.projects.rules import assert_accepts_cost

    if stored is None or stored.get("project_id") != entry.project_id:
        assert_accepts_cost(entry.project)


def check_entry(entry: TimeEntry, stored: dict[str, Any] | None) -> None:
    """The rules of a save that changes the entry's time (``TimeEntry.save``)."""
    if entry.deleted_at is not None or not content_changed(entry, stored):
        return
    assert_project_open(entry, stored)
    assert_day_cap(entry)
