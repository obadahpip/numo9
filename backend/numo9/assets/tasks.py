"""Background jobs of Fixed assets (discovered by Celery): the hourly dispatch of the monthly
depreciation auto-run and the per-organisation run (I-02-T09, ``numo9.assets.jobs``); "apply a
depreciation template to existing assets" (I-04-T07, ``numo9.assets.template_apply``)."""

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


@org_job(name="numo9.assets.template_apply", queue=DEFAULT, max_retries=2)
def template_apply_job(*, org_id: str, version_id: str, asset_ids: list[str]) -> dict[str, Any]:
    from numo9.jobs.runtime import current_job
    from numo9.tenancy.models import Organisation

    from .template_apply import apply_to_assets
    from .template_models import TemplateVersion

    organisation = Organisation.objects.get(public_id=org_id)
    version = TemplateVersion.objects.select_related("template").get(public_id=version_id)
    run = current_job()
    return apply_to_assets(organisation, version, asset_ids, user=getattr(run, "created_by", None))


__all__ = ["depreciation_auto_run_job", "depreciation_auto_runs_job", "template_apply_job"]
