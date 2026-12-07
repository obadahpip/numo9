"""The K-05 dashboard widget "Deadline calendar" (O-04-T16): the organisation's month at a glance.

``deadline_calendar(organisation, today)`` — the deadlines of the month grid containing today
(Monday-first weeks, as the screen draws it: the first Monday on or before the 1st to the last
Sunday on or after the month's end), **the same rows** ``GET o/<org>/deadlines`` answers for that
range (``org_api.org_rows``), and ``next``: the first ``NEXT`` not filed / paid from today. The
frontend's ``MiniCalendar`` (exported for the O-05 portal home) draws them and asks the list API
for other months. Registered in the widget library (feature ``tax.returns.read``, permission
``tax.returns.view`` — as the "deadlines" widget) from ``DeadlinesConfig.ready``.
"""

from __future__ import annotations

import calendar
import datetime as dt
from typing import Any

from django.utils.translation import gettext_lazy as _

KEY = "deadline_calendar"
NEXT = 3


def month_grid(today: dt.date) -> tuple[dt.date, dt.date]:
    first = today.replace(day=1)
    last = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    start = first - dt.timedelta(days=first.weekday())
    end = last + dt.timedelta(days=6 - last.weekday())
    return start, end


def deadline_calendar(organisation: Any, today: dt.date) -> dict[str, Any]:
    from .org_api import org_rows

    start, end = month_grid(today)
    items = org_rows(organisation, start, end)
    upcoming = org_rows(organisation, today, today + dt.timedelta(days=90))
    pending = [row for row in upcoming if row["status"] not in ("filed", "paid")]
    return {
        "month": today.strftime("%Y-%m"),
        "range": {"from": start.isoformat(), "to": end.isoformat()},
        "items": items,
        "next": pending[:NEXT],
    }


def register() -> None:
    from numo9.dashboard.api import PERMISSIONS
    from numo9.dashboard.data import register_service
    from numo9.dashboard.widgets import LIBRARY, WidgetType

    LIBRARY[KEY] = WidgetType(
        KEY,
        _("Deadline calendar"),
        _("This month's filing and payment deadlines on a calendar, with the next ones due."),
        "tax.returns.read",
    )
    PERMISSIONS[KEY] = "tax.returns.view"
    register_service(KEY, lambda org, user, settings, today: deadline_calendar(org, today))
