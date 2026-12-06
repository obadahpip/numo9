"""Background jobs of Payroll (discovered by Celery): the pay-run calculation of a large run
(N-04-T19, ``numo9.payroll.statutory.orchestrator``); the recomputation of draft runs when an
edition is activated (N-12-T10, ``numo9.payroll.statutory.recompute``); the pay-stub batches
(N-05-T04): ``generate_stubs`` — ``stubs.dispatch`` renders a single chunk itself or runs the chunks
as a chord of ``render_stub_chunk`` tasks with the ``finish_stub_batch`` callback."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.jobs.queues import REPORTS
from numo9.jobs.runtime import org_job, platform_job
from numo9.tenancy.tasks import org_task

from .statutory.orchestrator import JOB
from .statutory.recompute import JOB as RECOMPUTE_JOB
from .stubs import JOB as STUBS_JOB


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


@org_job(name=STUBS_JOB, queue=REPORTS, max_retries=2, atomic=False)
def generate_stubs(*, org_id: str, batch: str) -> dict[str, Any]:
    from .models import PayStubBatch
    from .stubs import dispatch

    found = PayStubBatch.objects.select_related("organisation").get(public_id=batch)
    return dispatch(found)


@org_task(name="numo9.payroll.render_stub_chunk", queue=REPORTS)
def render_stub_chunk(*, org_id: str, stubs: list[int]) -> dict[str, int]:
    from .stubs import render_chunk

    return render_chunk(list(stubs))


@org_task(name="numo9.payroll.finish_stub_batch", queue=REPORTS)
def finish_stub_batch(*args: Any, org_id: str, batch: str) -> dict[str, Any]:
    """The chord's callback (``args``: the chunks' results, unused — the stubs' statuses count)."""
    from .models import PayStubBatch
    from .stubs import finish

    found = finish(PayStubBatch.objects.select_related("organisation").get(public_id=batch))
    return {"batch": batch, "status": found.status, "ready": found.ready, "failed": found.failed}


__all__ = [
    "calculate_run_job",
    "finish_stub_batch",
    "generate_stubs",
    "recompute_drafts_job",
    "render_stub_chunk",
]
