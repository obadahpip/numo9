"""Background jobs of the people app (A-08 job tasks)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import org_job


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
