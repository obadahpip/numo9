"""Background jobs of the purchases app (discovered by Celery): recurring bills (E-03-T02),
stale-dated cheques (E-06-T09)."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .cheques import mark_stale_all
from .recurring_bills import JOB as RECURRING_BILLS
from .recurring_bills import generate_all


@platform_job(name=RECURRING_BILLS, queue=DEFAULT, atomic=False)
def recurring_bills() -> dict[str, int]:
    """Hourly (beat): every organisation's due recurring bills on its own date — each occurrence
    commits on its own (its run row makes it safe to repeat)."""
    return generate_all()


STALE_CHEQUES = "numo9.purchases.stale_cheques"


@platform_job(name=STALE_CHEQUES, queue=DEFAULT, atomic=False)
def stale_cheques() -> dict[str, int]:
    """Daily (beat): issued or printed cheques not cleared after the organisation's days
    (``cheque_stale_days``, default 180) become Stale-dated — each cheque on its own (safe to
    repeat: a stale cheque is no longer a candidate)."""
    return mark_stale_all()
