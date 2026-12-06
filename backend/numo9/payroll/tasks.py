"""Background jobs of Payroll (discovered by Celery): the pay-run calculation of a large run
(N-04-T19, ``numo9.payroll.statutory.orchestrator``); the recomputation of draft runs when an
edition is activated (N-12-T10, ``numo9.payroll.statutory.recompute``)."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.jobs.queues import REPORTS
from numo9.jobs.runtime import org_job, platform_job

from .statutory.orchestrator import JOB
from .statutory.recompute import JOB as RECOMPUTE_JOB


@org_job(name=JOB, queue=REPORTS, max_retries=2, label=_("Pay run calculation"))
def calculate_run_job(*, org_id: str, run_id: str) -> dict[str, Any]:
    """Calculate a pay run (``orchestrator.calculate_run``) in one transaction, progress to the
    job tray every ``runs.PROGRESS_CHUNK`` lines."""
    from numo9.jobs.runtime import current_job
    from numo9.tenancy.models import Organisation

    from .statutory.orchestrator import run_job_body

    organisation = Organisation.objects.get(public_id=org_id)
    job = current_job()
    return run_job_body(organisation, run_id, getattr(job, "created_by", None))


@platform_job(
    name=RECOMPUTE_JOB,
    queue=REPORTS,
    max_retries=2,
    atomic=False,
    label=_("Draft pay runs recalculated with a new payroll edition"),
)
def recompute_drafts_job(*, edition_id: str) -> dict[str, Any]:
    """Recompute the calculated runs an activated edition now covers (each run its own
    transaction); the result is the difference report."""
    from .models import PayrollEdition
    from .statutory.recompute import recompute_for

    return recompute_for(PayrollEdition._base_manager.get(public_id=edition_id))


__all__ = ["calculate_run_job", "recompute_drafts_job"]
