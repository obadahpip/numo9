"""Background jobs of tax-payment providers (discovered by Celery): the status poller
(P-06-T13, ``numo9.taxproviders.poller``)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .poller import JOB, poll_due


@platform_job(name=JOB, queue=DEFAULT, atomic=False)
def poll_job() -> dict[str, int]:
    """Every 5 minutes (beat): the payments whose next status check has come — 5-minute checks
    for the first 24 hours, then hourly, none once final. Each payment in its own transaction."""
    return poll_due()
