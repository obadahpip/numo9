"""Background jobs of the deadline calendar (discovered by Celery): the debounced regeneration of
one organisation (O-04-T09, ``events.enqueue``) and the nightly full regeneration (O-04-T10)."""

from __future__ import annotations

from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import org_job

JOB = "numo9.deadlines.regenerate"


@org_job(name=JOB, queue=DEFAULT, max_retries=3)
def regenerate_job(*, org_id: str, reason: str = "") -> dict[str, Any]:
    """The organisation's calendar regenerated from its sources (``engine.regenerate``)."""
    from numo9.tenancy.models import Organisation

    from .engine import regenerate

    organisation = Organisation.objects.get(public_id=org_id)
    return {"reason": reason, **regenerate(organisation)}
