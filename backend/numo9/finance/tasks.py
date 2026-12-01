"""Background jobs of the Finance module (discovered by Celery): the hourly loan-posting tick
(FN-03-T05) — each organisation on its own date, idempotent."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .jobs import JOB, post_due_all


@platform_job(name=JOB, queue=DEFAULT)
def post_loan_payments_job() -> dict[str, int]:
    return post_due_all()


__all__ = ["post_loan_payments_job"]
