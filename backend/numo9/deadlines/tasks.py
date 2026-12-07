"""Background jobs of the deadline calendar (discovered by Celery): the debounced regeneration of
one organisation (O-04-T09, ``events.enqueue``) and the nightly full regeneration (O-04-T10)."""

from __future__ import annotations

from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import org_job, platform_job

JOB = "numo9.deadlines.regenerate"
NIGHTLY_JOB = "numo9.deadlines.regenerate_all"


@org_job(name=JOB, queue=DEFAULT, max_retries=3)
def regenerate_job(*, org_id: str, reason: str = "") -> dict[str, Any]:
    """The organisation's calendar regenerated from its sources (``engine.regenerate``)."""
    from numo9.tenancy.models import Organisation

    from .engine import regenerate

    organisation = Organisation.objects.get(public_id=org_id)
    return {"reason": reason, **regenerate(organisation)}


@platform_job(name=NIGHTLY_JOB, queue=DEFAULT, atomic=False)
def regenerate_all_job() -> dict[str, Any]:
    """Nightly (beat): every organisation's calendar regenerated, each in its own transaction;
    the run's duration and changes recorded for the metrics (O-04-T10)."""
    from .nightly import regenerate_all

    return regenerate_all()
