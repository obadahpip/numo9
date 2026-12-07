"""Celery tasks of the Xero importer (discovered by Celery): the parser job (T-01-T14).

``start_parse(file, user)`` starts ``numo9.xero_import.parse`` once per file and parse (A-08
idempotency key ``<file>:<parse key>``: the same file and mapping twice runs once). The job is
not atomic: every 2,000-row chunk commits with its own key, the job tray shows rows done of
rows, and a restarted job (worker lost) carries on after the chunks already written. When it
ends, the person who started it gets the "Files checked" notification.
"""

from __future__ import annotations

from typing import Any

from numo9.jobs.models import JobRun
from numo9.jobs.queues import REPORTS
from numo9.jobs.runtime import org_job, report_progress, start_job

from .models import ImportFile
from .parsing import parse_file, parse_key

JOB = "numo9.xero_import.parse"
IMPORT_JOB = "numo9.xero_import.import"


@org_job(name=JOB, queue=REPORTS, atomic=False, max_retries=3)
def parse_job(*, org_id: str, file_id: str, user_id: int | None = None) -> dict[str, Any]:
    file = ImportFile.objects.get(public_id=file_id)
    stats = parse_file(file, progress=lambda done, total: report_progress(done, total, file.name))
    if user_id:
        notify_parsed(file, user_id)
    return {"file": file_id, "rows": stats}


def notify_parsed(file: ImportFile, user_id: int) -> None:
    from numo9.accounts.models import User
    from numo9.notifications.services import notify

    from .notices import PARSED_EVENT

    person = User.objects.filter(pk=user_id).first()
    if person is None or "error" in file.row_stats:
        return
    stats = file.row_stats
    notify(
        PARSED_EVENT,
        [person],
        params={
            "file": file.name,
            "rows": file.row_count,
            "ok": stats.get("ok", 0),
            "warnings": stats.get("warning", 0),
            "rejected": stats.get("rejected", 0),
        },
        link=f"/o/{file.organisation.public_id}/settings/data/move-to-numo9",
        organisation=file.organisation,
    )


def start_parse(file: ImportFile, *, user: Any = None) -> JobRun:
    run: JobRun = start_job(
        parse_job,
        organisation=file.organisation,
        key=f"{file.public_id}:{parse_key(file)}",
        created_by=user if getattr(user, "pk", None) else None,
        file_id=str(file.public_id),
        user_id=user.pk if getattr(user, "pk", None) else None,
    )
    return run


# ---- the import (T-01-T44) ----------------------------------------------------------------------


@org_job(name=IMPORT_JOB, queue=REPORTS, atomic=False, max_retries=3)
def import_job(*, org_id: str, batch_id: str, user_id: int | None = None) -> dict[str, Any]:
    """Run (or resume) the batch's import: each loader commits on its own, so a retried job —
    a lost worker — carries on after the loaders already done (``importer``)."""
    from numo9.accounts.models import User

    from .importer import run_import
    from .models import ImportBatch

    batch = ImportBatch.objects.get(public_id=batch_id)
    person = User.objects.filter(pk=user_id).first() if user_id else None
    state = run_import(batch, user=person)
    if person is not None:
        notify_imported(batch, person)
    return {"batch": batch_id, "counts": state.get("counts", {})}


def notify_imported(batch: Any, person: Any) -> None:
    from numo9.notifications.services import notify

    from .notices import IMPORTED_EVENT

    counts = (batch.stats.get("import") or {}).get("counts") or {}
    notify(
        IMPORTED_EVENT,
        [person],
        params={
            "created": counts.get("create", 0),
            "updated": counts.get("update", 0),
            "rejected": counts.get("reject", 0),
        },
        link=f"/o/{batch.organisation.public_id}/settings/data/move-to-numo9",
        organisation=batch.organisation,
    )


def start_import(batch: Any, *, user: Any = None) -> JobRun:
    from .importer import check_can_import

    check_can_import(batch)
    run: JobRun = start_job(
        import_job,
        organisation=batch.organisation,
        key=f"{batch.public_id}:import:{(batch.stats.get('dry_run') or {}).get('ran_at', '')}",
        created_by=user if getattr(user, "pk", None) else None,
        batch_id=str(batch.public_id),
        user_id=user.pk if getattr(user, "pk", None) else None,
    )
    return run
