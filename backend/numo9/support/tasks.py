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


EXPIRE_ACCESS_JOB = "numo9.support.expire_data_access"


@platform_job(name=EXPIRE_ACCESS_JOB, queue=DEFAULT)
def expire_data_access_job() -> int:
    """Just-in-time database roles past their expiry are dropped (T-05H-T07)."""
    from .access import expire_due

    return expire_due()
