"""Background jobs of Fixed assets (discovered by Celery): the hourly dispatch of the monthly
depreciation auto-run and the per-organisation run (I-02-T09, ``numo9.assets.jobs``)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import org_job, platform_job

from .jobs import DISPATCH_JOB, RUN_JOB, auto_run, dispatch


@platform_job(name=DISPATCH_JOB, queue=DEFAULT)
def depreciation_auto_runs_job() -> dict[str, int]:
    return dispatch()


@org_job(name=RUN_JOB, queue=DEFAULT, max_retries=2)
def depreciation_auto_run_job(*, org_id: str, period_end: str) -> dict[str, Any]:
    from numo9.tenancy.models import Organisation

    organisation = Organisation.objects.get(public_id=org_id)
    return auto_run(organisation, dt.date.fromisoformat(period_end))


__all__ = ["depreciation_auto_run_job", "depreciation_auto_runs_job"]
