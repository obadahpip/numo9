"""Background jobs of Leave (discovered by Celery): the daily dispatch of the year-end carry-over
and of the expiry of carried days, and the per-organisation jobs (M-03-T06,
``numo9.leave.carry_over``)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import org_job, platform_job

from .carry_over import CARRY_OVER_JOB, DISPATCH_JOB, EXPIRY_JOB, close_year, dispatch, expire_due


@platform_job(name=DISPATCH_JOB, queue=DEFAULT)
def year_end_job() -> dict[str, int]:
    return dispatch()


@org_job(name=CARRY_OVER_JOB, queue=DEFAULT, max_retries=2)
def carry_over_job(*, org_id: str, year: int) -> dict[str, Any]:
    from numo9.tenancy.models import Organisation

    return close_year(Organisation.objects.get(public_id=org_id), int(year))


@org_job(name=EXPIRY_JOB, queue=DEFAULT, max_retries=2)
def expire_carried_job(*, org_id: str, today: str) -> dict[str, int]:
    from numo9.tenancy.models import Organisation

    return expire_due(Organisation.objects.get(public_id=org_id), dt.date.fromisoformat(today))


__all__ = ["carry_over_job", "expire_carried_job", "year_end_job"]
