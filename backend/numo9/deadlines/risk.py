"""The risk badge [EXTRA E3] (O-04-T12 API, T15 screen).

``risk(deadline, now)`` → ``{"level", "reasons"}``:

- ``high`` — the deadline is overdue (``reasons: ["overdue"]``);
- ``medium`` — not done, due within ``RISK_DAYS`` (7) and the work has not started (no return
  prepared, no payment scheduled or made, the engagement not in progress, the slips not reviewed
  — ``details.started`` set by the regeneration): ``["due_within_7_days", "not_started"]``;
- ``none`` otherwise (done deadlines never carry a risk).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from .models import DONE_STATUSES, DeadlineStatus
from .status import current

RISK_DAYS = 7


def risk(deadline: Any, now: dt.datetime) -> dict[str, Any]:
    status = current(deadline, now)
    if status in DONE_STATUSES:
        return {"level": "none", "reasons": []}
    if status == DeadlineStatus.OVERDUE:
        return {"level": "high", "reasons": ["overdue"]}
    soon = deadline.due_at - now <= dt.timedelta(days=RISK_DAYS)
    if soon and (deadline.details or {}).get("started") is False:
        return {"level": "medium", "reasons": ["due_within_7_days", "not_started"]}
    return {"level": "none", "reasons": []}
