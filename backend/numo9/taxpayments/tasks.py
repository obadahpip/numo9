"""Background jobs of tax payments (discovered by Celery): the nightly obligation rebuild
(G-09-T07, ``numo9.taxpayments.refresh``)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .refresh import JOB, refresh_all
from .scheduling import JOB as SCHEDULED_JOB
from .scheduling import run_due


@platform_job(name=JOB, queue=DEFAULT, atomic=False)
def refresh_obligations_job() -> dict[str, int]:
    """Nightly (beat): every organisation's tax obligations rebuilt from their sources; amounts
    paid never change. Each organisation in its own transaction."""
    return refresh_all()


@platform_job(name=SCHEDULED_JOB, queue=DEFAULT, atomic=False)
def scheduled_job() -> dict[str, int]:
    """Hourly (beat): scheduled payments whose date has come are sent once (or reminded on the
    assisted route); reminders 3 business days before and on the due date, once each."""
    return run_due()
