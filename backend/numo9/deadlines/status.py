"""Deadline status (O-04-T11 completes it with the sources).

``time_status(due_at, now)`` — ``overdue`` once ``now`` is past ``due_at`` (23:59:59 of the due
date in the organisation's time zone), ``due_soon`` within ``DUE_SOON_DAYS`` before, else
``upcoming`` (the G-03a / N-07 / K-05 rule: 14 days).

``resolve(deadline, now, done="")`` — ``done`` (``filed`` / ``paid``) when the source says so,
else the time status.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from .models import DeadlineStatus

DUE_SOON_DAYS = 14


def time_status(due_at: dt.datetime, now: dt.datetime) -> str:
    if now > due_at:
        return DeadlineStatus.OVERDUE
    if due_at - now <= dt.timedelta(days=DUE_SOON_DAYS):
        return DeadlineStatus.DUE_SOON
    return DeadlineStatus.UPCOMING


def resolve(deadline: Any, now: dt.datetime, done: str = "") -> str:
    return done or time_status(deadline.due_at, now)


def resolve_planned(ctx: Any, item: Any, now: dt.datetime, sticky: str = "") -> str:
    """The status of a generated row: kept done (``sticky``), else the time status."""
    return sticky or time_status(item.due_at, now)


def mark_paid(obligation: Any, payload: dict[str, Any]) -> int:
    """G-09 paid (``taxpayments.downstream.PAID_HOOKS``): the obligation's payment deadline is
    paid now — found by the natural key G-09 publishes (``payload["deadline"]["natural_key"]``).
    Returns the rows changed (0 when the calendar has no such deadline yet: the regeneration
    that follows resolves it from the obligation)."""
    from django.utils import timezone

    from numo9.tenancy.context import org_context

    from .models import Deadline

    key = ((payload or {}).get("deadline") or {}).get("natural_key")
    if not key:
        return 0
    with org_context(obligation.organisation):
        changed: int = (
            Deadline.objects.filter(natural_key=key, deleted_at__isnull=True)
            .exclude(status=DeadlineStatus.PAID)
            .update(status=DeadlineStatus.PAID, paid_at=timezone.now())
        )
    return changed
