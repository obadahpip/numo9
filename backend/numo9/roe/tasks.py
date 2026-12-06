"""Background jobs of Records of Employment (discovered by Celery): the hourly reminder job
(N-09-T07, ``numo9.roe.reminders``)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .reminders import JOB, run_daily


@platform_job(name=JOB, queue=DEFAULT, atomic=False)
def daily_job() -> dict[str, int]:
    """Hourly (beat): the ROE due / overdue reminders on each organisation's local date, once
    each (``reminders.run_daily``)."""
    return run_daily()
