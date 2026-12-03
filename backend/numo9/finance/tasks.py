"""Background jobs of the Finance module (discovered by Celery): the hourly loan-posting tick
(FN-03-T05) and the monthly interest run (FN-04-T07, checked hourly so each organisation runs on
the 1st of its own month) — each organisation on its own date, idempotent."""

from __future__ import annotations

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job

from .interest_run import JOB as INTEREST_JOB
from .interest_run import run_due
from .jobs import JOB, post_due_all


@platform_job(name=JOB, queue=DEFAULT)
def post_loan_payments_job() -> dict[str, int]:
    return post_due_all()


@platform_job(name=INTEREST_JOB, queue=DEFAULT)
def interest_runs_job() -> dict[str, int]:
    return run_due()


__all__ = ["interest_runs_job", "post_loan_payments_job"]
