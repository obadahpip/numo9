"""Background jobs of Remittances (discovered by Celery): the hourly status / reminder job
(N-07-T08, ``numo9.remittances.status``)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .status import JOB, run_daily


@platform_job(name=JOB, queue=DEFAULT, atomic=False)
def daily_job() -> dict[str, int]:
    """Hourly (beat): statuses on each organisation's local date and the 7 / 3 / 1-day and overdue
    reminders, once each (``status.run_daily``). Each remittance is its own transaction."""
    return run_daily()
