"""Background jobs of year-end slips (discovered by Celery): the daily due-date reminder job
(N-08-T22, ``numo9.yearend.reminders``)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .reminders import JOB, run_daily


@platform_job(name=JOB, queue=DEFAULT, atomic=False)
def daily_job() -> dict[str, int]:
    """Daily (beat): the 30 / 14 / 7 / 1-day and overdue reminders of the slips' due date, once
    each per organisation and tax year (``reminders.run_daily``)."""
    return run_daily()
