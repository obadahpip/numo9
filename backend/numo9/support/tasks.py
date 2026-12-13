"""Background jobs of the support app (discovered by Celery)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

PUSH_PENDING_JOB = "numo9.support.push_pending"


@platform_job(name=PUSH_PENDING_JOB, queue=DEFAULT)
def push_pending_job() -> int:
    """Requests GitHub could not take yet are sent again (T-05H-T05)."""
    from .services import push_pending

    return push_pending()
