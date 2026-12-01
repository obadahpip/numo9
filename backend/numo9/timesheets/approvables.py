"""Time in the approvals inbox (C-04-T08): one item per person and week waiting for approval.

An approver (``accounting.time.approve``) sees every person's submitted week; their own weeks are
listed as "You created this" and never approvable by them. Everyone else sees only their own
submitted weeks. The amount is the week's billable value (hours × rate); the item opens the time
approval inbox filtered on the person and the week.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.rbac.inbox import Approvable, approvables, item

from .models import TimeEntry, TimeEntryStatus

PERMISSION = "accounting.time.approve"
FEATURE = "accounting.project_time.approve"


def week_of(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def time_items(user: Any, organisation: Any, may_approve: bool) -> list[dict[str, Any]]:
    entries = TimeEntry.objects.filter(
        status=TimeEntryStatus.SUBMITTED, deleted_at__isnull=True
    ).select_related("user", "submitted_by", "created_by")
    if not may_approve:
        entries = entries.filter(user=user)
    weeks: dict[tuple[int, dt.date], list[TimeEntry]] = {}
    for entry in entries.order_by("submitted_at", "pk"):
        weeks.setdefault((entry.user_id, week_of(entry.date)), []).append(entry)
    out: list[dict[str, Any]] = []
    for (_person, monday), rows in weeks.items():
        first = rows[0]
        minutes = sum(e.minutes or 0 for e in rows)
        value = sum(
            (
                Decimal(e.rate) * Decimal(e.minutes or 0) / Decimal(60)
                for e in rows
                if e.billable and e.rate is not None
            ),
            Decimal(0),
        )
        mine = any(user.pk in {e.user_id, e.submitted_by_id, e.created_by_id} for e in rows)
        out.append(
            item(
                kind="time",
                id=f"{first.user.public_id}:{monday.isoformat()}",
                title=first.user.name or first.user.email,
                subtitle=_("Week of %(week)s · %(hours)s h")
                % {"week": monday.isoformat(), "hours": f"{minutes // 60}:{minutes % 60:02d}"},
                amount=value,
                date=monday,
                url=(
                    f"/o/{organisation.public_id}/projects/time-approvals"
                    f"?user={first.user.public_id}&week={monday.isoformat()}"
                ),
                submitted_by=first.submitted_by,
                submitted_at=first.submitted_at,
                created_by=first.created_by,
                blocked="self" if mine or not may_approve else None,
                limit=None,
            )
        )
    return out


def register_time_approvals() -> None:
    approvables.register(
        Approvable(
            kind="time",
            label=gettext_lazy("Timesheets"),
            permission=PERMISSION,
            feature=FEATURE,
            items=time_items,
        )
    )
