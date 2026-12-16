"""Background jobs of the people app (A-08 job tasks)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import org_job, platform_job


@org_job(name="numo9.people.instantiate_checklist", queue=DEFAULT, max_retries=3)
def instantiate_checklist(*, org_id: str, worker: str, kind: str, anchor: str) -> dict[str, Any]:
    """Create the worker's onboarding / offboarding checklist (M-04-T03); idempotent."""
    from .checklists import instantiate
    from .models import Worker

    row = Worker.objects.get(public_id=worker)
    checklist = instantiate(row, kind, dt.date.fromisoformat(anchor))
    if checklist is None:
        return {"created": False, "reason": "no_default_template"}
    return {
        "created": True,
        "checklist": str(checklist.public_id),
        "items": checklist.items.count(),
    }


@platform_job(name="numo9.people.timesheet_reminders", queue=DEFAULT, atomic=False)
def timesheet_reminders() -> int:
    """Fridays (beat): self-service people with time of this week still to submit are reminded
    once for the week (Y-03-T23, ``self_service_notices.remind_timesheets``)."""
    from .self_service_notices import remind_timesheets

    return remind_timesheets()
