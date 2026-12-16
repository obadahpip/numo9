"""Pay stub generation (N-05-T04): a background job after posting, a Celery chord of chunks, the
PDFs in A-06 object storage, one ``PayStub`` row per employee and version.

**When.** Stubs exist only for posted (or paid) runs. When a run becomes posted, the ``post_save``
receiver ``on_run_saved`` schedules ``start_generation(run)`` for when the transaction commits
(a rolled-back posting makes nothing); people may also start it (the API, N-05-T08) — again a
no-op while the run's stubs exist.

**How.**

1. ``prepare(run, …)`` → ``PayStubBatch`` — under a row lock on the run: one ``PayStub`` per line
   still without a stub (``pending``, version 1), its figures assembled once
   (``stub_data.assemble_run``) and kept as ``data`` (what is issued stays what was issued). A
   re-issue (N-05-T10) prepares the next version of the lines it names instead. Idempotent: an
   initial batch is made once per run;
2. ``start_generation`` starts the A-08 job ``numo9.payroll.generate_stubs`` (idempotency key
   ``stubs:<batch public id>``: the same batch is never generated twice, a retried worker skips
   finished stubs);
3. the job (``dispatch``) splits the pending stubs into chunks of ``CHUNK_SIZE`` and runs them as a
   **Celery chord** — a group of ``render_stub_chunk`` tasks (parallel on the workers) whose
   callback ``finish_stub_batch`` closes the batch. A batch of one chunk is rendered in the job
   itself (no chord needed), with progress in the job tray;
4. ``render_chunk(stub ids)`` renders the chunk's stubs with ``stub_pdf.render_many`` (one
   WeasyPrint layout per chunk and language, split per stub), stores each PDF under the
   organisation's prefix (``numo9.files.storage``: ``org/<id>/YYYY/MM/<random>/Pay-stub-….pdf``)
   and marks the stub ``ready`` (size, SHA-256, time) — or ``failed`` with the error, without
   stopping the others. A stub already ready is skipped (safe to repeat). A new version becomes
   the **current** one when it is ready; the previous version stays, not current;
5. ``finish(batch)`` counts: done (all ready), partial (some failed — retry with
   ``retry_failed``) or failed; audited (``payroll.payrun.stubs_generated``); then each ready
   stub is emailed to its employee once (``stub_email``, N-05-T05).

``CHUNK_SIZE`` 50: big enough that one layout serves many stubs, small enough that a 500-employee
run is ten tasks spread over the workers. Measured throughput: ``tests/test_payroll_stub_jobs.py``.
"""

from __future__ import annotations

import hashlib
from typing import Any

from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from . import runs as machine
from .models import (
    POSTED_STATUSES,
    PayRun,
    PayRunStatus,
    PayStub,
    PayStubBatch,
    PayStubBatchKind,
    PayStubBatchStatus,
    PayStubStatus,
)

CHUNK_SIZE = 50
JOB = "numo9.payroll.generate_stubs"


class StubsRefused(machine.PayRunRefused):
    """Stubs can't be made (run not posted, nothing to re-issue…): 409 with the code."""


def assert_posted(run: PayRun) -> None:
    if run.status not in POSTED_STATUSES:
        raise StubsRefused(
            _("%(run)s isn't posted yet: pay stubs are made once the run is posted."),
            code="payroll.stubs.not_posted",
            params={"run": str(run)},
        )


def _language(worker: Any) -> str:
    from numo9.i18n.locale import normalise_locale

    return normalise_locale(worker.language) or "en-ca"


def prepare(
    run: PayRun,
    user: Any = None,
    *,
    kind: str = PayStubBatchKind.INITIAL,
    lines: list[Any] | None = None,
    reason: str = "",
    source_run: PayRun | None = None,
) -> PayStubBatch:
    """The batch of ``run``'s stubs to make (module docstring, step 1)."""
    from .stub_data import assemble_run

    person = machine.person(user)
    with org_context(run.organisation), transaction.atomic():
        current = machine.locked(run)
        assert_posted(current)
        if kind == PayStubBatchKind.INITIAL:
            existing: PayStubBatch | None = PayStubBatch.objects.filter(
                run=current, kind=PayStubBatchKind.INITIAL
            ).first()
            if existing is not None:
                return existing
            done = set(PayStub.objects.filter(run=current).values_list("line_id", flat=True))
            line_ids = [pk for pk in current.lines.values_list("pk", flat=True) if pk not in done]
        else:
            line_ids = [getattr(line, "pk", line) for line in (lines or [])]
        batch: PayStubBatch = PayStubBatch.objects.create(
            organisation=current.organisation,
            run=current,
            kind=kind,
            total=len(line_ids),
            created_by=person,
        )
        if not line_ids:
            return _close(batch)
        versions = dict(
            PayStub.objects.filter(line_id__in=line_ids)
            .values("line_id")
            .annotate(top=models.Max("version"))
            .values_list("line_id", "top")
        )
        previous = {
            stub.line_id: stub
            for stub in PayStub.objects.filter(line_id__in=line_ids, is_current=True)
        }
        reissue = kind == PayStubBatchKind.REISSUE
        for data in assemble_run(current, lines=line_ids, reissue=reissue):
            line_id = data.line_id
            version = (versions.get(line_id) or 0) + 1
            PayStub.objects.create(
                organisation=current.organisation,
                run=current,
                line_id=line_id,
                worker_id=_worker_id(current, line_id),
                batch=batch,
                version=version,
                is_current=version == 1,  # a new version becomes current when it is ready
                status=PayStubStatus.PENDING,
                language=data.employee.language or "en-ca",
                data=data.as_dict(),
                net=data.net,
                reason=reason if version > 1 else "",
                replaces=previous.get(line_id) if version > 1 else None,
                source_run=source_run,
                created_by=person,
            )
        return batch


def _worker_id(run: PayRun, line_id: int) -> int:
    return int(run.lines.filter(pk=line_id).values_list("worker_id", flat=True).get())


def _close(batch: PayStubBatch) -> PayStubBatch:
    batch.status = PayStubBatchStatus.DONE
    batch.finished_at = timezone.now()
    batch.save(update_fields=["status", "finished_at", "updated_at"])
    return batch


def start_generation(
    run: PayRun, user: Any = None, *, batch: PayStubBatch | None = None
) -> PayStubBatch:
    """Prepare (when no batch is given) and start the generation job (step 2)."""
    from numo9.jobs.runtime import start_job

    from .tasks import generate_stubs

    batch = batch or prepare(run, user)
    if batch.status in (PayStubBatchStatus.DONE, PayStubBatchStatus.FAILED):
        return batch
    job = start_job(
        generate_stubs,
        organisation=run.organisation,
        key=f"stubs:{batch.public_id}",
        created_by=machine.person(user),
        batch=str(batch.public_id),
    )
    if batch.job_id != job.pk:
        PayStubBatch.objects.filter(pk=batch.pk).update(job=job)
        batch.job = job
    return batch


def chunks_of(batch: PayStubBatch) -> list[list[int]]:
    ids = list(
        batch.stubs.filter(status=PayStubStatus.PENDING).order_by("id").values_list("pk", flat=True)
    )
    return [ids[i : i + CHUNK_SIZE] for i in range(0, len(ids), CHUNK_SIZE)]


def dispatch(batch: PayStubBatch) -> dict[str, Any]:
    """The job's body (step 3): one chunk inline, several as a chord."""
    with org_context(batch.organisation):
        return _dispatch(batch)


def _dispatch(batch: PayStubBatch) -> dict[str, Any]:
    from celery import chord

    from numo9.jobs.runtime import current_job, report_progress

    from .tasks import finish_stub_batch, render_stub_chunk

    chunks = chunks_of(batch)
    PayStubBatch.objects.filter(pk=batch.pk).update(
        status=PayStubBatchStatus.RUNNING,
        chunks=len(chunks),
        started_at=timezone.now(),
        updated_at=timezone.now(),
    )
    org_id = str(batch.organisation.public_id)
    if len(chunks) <= 1:
        for chunk in chunks:
            render_chunk(chunk)
            if current_job() is not None:
                report_progress(len(chunk), len(chunk))
        finish(batch)
        return {"batch": str(batch.public_id), "chunks": len(chunks), "chord": False}
    header = [render_stub_chunk.si(org_id=org_id, stubs=chunk) for chunk in chunks]
    chord(header)(finish_stub_batch.si(org_id=org_id, batch=str(batch.public_id)))
    return {"batch": str(batch.public_id), "chunks": len(chunks), "chord": True}


def _store(stub: PayStub, pdf: bytes, name: str) -> None:
    from numo9.files.storage import new_key, put_bytes

    key = new_key(stub.organisation, name)
    put_bytes(key, pdf, "application/pdf")
    stub.file_key = key
    stub.file_name = name
    stub.size = len(pdf)
    stub.sha256 = hashlib.sha256(pdf).hexdigest()


def _make_current(stub: PayStub) -> None:
    PayStub.objects.filter(line_id=stub.line_id, is_current=True).exclude(pk=stub.pk).update(
        is_current=False, updated_at=timezone.now()
    )
    stub.is_current = True


def render_chunk(stub_ids: list[int]) -> dict[str, int]:
    """Render and store a chunk of stubs (step 4); ``{"ready", "failed", "skipped"}``."""
    from .stub_pdf import StubToRender, render_many

    rows = list(
        PayStub._base_manager.filter(
            pk__in=stub_ids, status=PayStubStatus.PENDING, deleted_at__isnull=True
        )
        .select_related("organisation", "run", "replaces")
        .order_by("id")
    )
    counts = {"ready": 0, "failed": 0, "skipped": len(stub_ids) - len(rows)}
    if not rows:
        return counts
    organisation = rows[0].organisation
    with org_context(organisation):
        datas = _stub_data_of(rows)
        items = [
            StubToRender(
                data=datas[row.pk],
                language=row.language or "en-ca",
                version=row.version,
                replaces=row.replaces.version if row.replaces is not None else None,
                reason=row.reason,
            )
            for row in rows
        ]
        try:
            rendered = render_many(items, organisation)
        except Exception as error:  # noqa: BLE001 — one stub at a time then
            rendered = []
            first_error: Exception | None = error
        else:
            first_error = None
        for index, row in enumerate(rows):
            try:
                if first_error is not None:
                    from .stub_pdf import render_stub_pdf

                    item = items[index]
                    result = render_stub_pdf(
                        item.data,
                        organisation,
                        language=item.language,
                        version=item.version,
                        replaces=item.replaces,
                        reason=item.reason,
                    )
                else:
                    result = rendered[index]
                with transaction.atomic():
                    _store(row, result.pdf, result.file_name)
                    if row.version > 1:
                        _make_current(row)
                    row.status = PayStubStatus.READY
                    row.error = ""
                    row.generated_at = timezone.now()
                    row.save()
                counts["ready"] += 1
            except Exception as error:  # noqa: BLE001 — the stub fails, the chunk goes on
                PayStub.objects.filter(pk=row.pk).update(
                    status=PayStubStatus.FAILED,
                    error=str(error)[:500],
                    updated_at=timezone.now(),
                )
                counts["failed"] += 1
    return counts


def _stub_data_of(rows: list[PayStub]) -> dict[int, Any]:
    """Each stub's issued figures back as a ``StubData`` (from its ``data`` JSON)."""
    from .stub_data import from_dict

    return {row.pk: from_dict(row.data, line_id=row.line_id) for row in rows}


def finish(batch: PayStubBatch) -> PayStubBatch:
    """Close the batch (step 5) from its stubs' statuses."""
    from .audit import record

    with org_context(batch.organisation):
        counts = dict(
            batch.stubs.values("status").annotate(n=models.Count("id")).values_list("status", "n")
        )
        ready, failed = counts.get(PayStubStatus.READY, 0), counts.get(PayStubStatus.FAILED, 0)
        pending = counts.get(PayStubStatus.PENDING, 0)
        if failed and not ready:
            status = PayStubBatchStatus.FAILED
        elif failed or pending:
            status = PayStubBatchStatus.PARTIAL
        else:
            status = PayStubBatchStatus.DONE
        PayStubBatch.objects.filter(pk=batch.pk).update(
            status=status,
            ready=ready,
            failed=failed,
            finished_at=timezone.now(),
            updated_at=timezone.now(),
        )
        batch.refresh_from_db()
        run = batch.run
        record(
            run,
            "stubs_generated" if batch.kind == PayStubBatchKind.INITIAL else "stubs_reissued",
            run.status,
            batch.created_by,
            batch=str(batch.public_id),
            ready=ready,
            failed=failed,
            status=status,
        )
    _email(batch)
    _notify(batch)
    return batch


def _notify(batch: PayStubBatch) -> None:
    """Y-03-T23: each employee told in the app / on their phone that the stub is ready (once).
    Never fails the generation."""
    import logging

    from numo9.people.self_service_notices import stubs_ready

    try:
        stubs_ready(batch)
    except Exception:  # noqa: BLE001 — logged; the stubs stay available in self-service
        logging.getLogger("numo9.payroll.stubs").exception(
            "payroll.stubs.notify_failed", extra={"batch": str(batch.public_id)}
        )


def _email(batch: PayStubBatch) -> None:
    """Each ready stub of the batch emailed to its employee, once (N-05-T05). A failing email
    never fails the generation: the stubs are in self-service either way."""
    import logging

    from .stub_email import email_batch

    try:
        email_batch(batch)
    except Exception:  # noqa: BLE001 — logged; the stubs stay available in self-service
        logging.getLogger("numo9.payroll.stubs").exception(
            "payroll.stubs.email_failed", extra={"batch": str(batch.public_id)}
        )


def retry_failed(batch: PayStubBatch, user: Any = None) -> PayStubBatch:
    """Failed stubs back to pending and the batch generated again (a new job)."""
    with org_context(batch.organisation):
        batch.stubs.filter(status=PayStubStatus.FAILED).update(
            status=PayStubStatus.PENDING, error="", updated_at=timezone.now()
        )
        PayStubBatch.objects.filter(pk=batch.pk).update(
            status=PayStubBatchStatus.QUEUED, failed=0, updated_at=timezone.now()
        )
        batch.refresh_from_db()
    from numo9.jobs.runtime import start_job

    from .tasks import generate_stubs

    attempt = timezone.now().strftime("%Y%m%d%H%M%S%f")
    start_job(
        generate_stubs,
        organisation=batch.organisation,
        key=f"stubs:{batch.public_id}:retry:{attempt}",
        created_by=machine.person(user),
        batch=str(batch.public_id),
    )
    return batch


# ---- re-issue (N-05-T10) -------------------------------------------------------------------------

MIN_REASON = 10


def reissue(stub: PayStub, user: Any, reason: str, *, source_run: PayRun | None = None) -> PayStub:
    """Re-issue a stub after a correction (N-05-T10): a **new version** of the line's stub,
    assembled from the run line and the year to date as they stand now, stamped "Re-issued —
    replaces version n" with the reason; generated by the same job (a reissue batch) and made
    current once ready. The previous version is kept, unchanged and downloadable. Returns the new
    (pending) version. Refused: no reason (``payroll.stubs.reason_required``), not the current
    version (``payroll.stubs.not_current``), a re-issue of the line still being made
    (``payroll.stubs.reissue_pending``), the run not posted."""
    text = " ".join((reason or "").split())
    if len(text) < MIN_REASON:
        raise StubsRefused(
            _("Say why the stub is re-issued (at least %(min)d characters)."),
            code="payroll.stubs.reason_required",
            params={"min": MIN_REASON},
        )
    with org_context(stub.organisation):
        if not stub.is_current:
            raise StubsRefused(
                _("Version %(version)s isn't the current stub: re-issue the current one."),
                code="payroll.stubs.not_current",
                params={"version": stub.version},
            )
        if PayStub.objects.filter(
            line_id=stub.line_id, version__gt=stub.version, status=PayStubStatus.PENDING
        ).exists():
            raise StubsRefused(
                _("A new version of this stub is already being made."),
                code="payroll.stubs.reissue_pending",
            )
        batch = prepare(
            stub.run,
            user,
            kind=PayStubBatchKind.REISSUE,
            lines=[stub.line_id],
            reason=text,
            source_run=source_run,
        )
        start_generation(stub.run, user, batch=batch)
        created: PayStub = PayStub.objects.get(batch=batch, line_id=stub.line_id)
    return created


# ---- after posting ------------------------------------------------------------------------------


def on_run_saved(sender: Any, instance: PayRun, **kwargs: Any) -> None:
    """``post_save`` of ``PayRun``: a posted run gets its stubs once the transaction commits."""
    if kwargs.get("raw") or instance.status != PayRunStatus.POSTED or instance.deleted_at:
        return
    run_id, organisation = instance.pk, instance.organisation

    def later() -> None:
        with org_context(organisation):
            run = PayRun.objects.filter(pk=run_id).first()
            if run is None or run.status not in POSTED_STATUSES:
                return
            if PayStubBatch.objects.filter(run=run, kind=PayStubBatchKind.INITIAL).exists():
                return
            start_generation(run, run.posted_by)  # its batch queries are organisation-scoped

    transaction.on_commit(later)


def stub_file_url(stub: PayStub, *, download: bool = True) -> Any:
    """A 5-minute signed URL of a ready stub's PDF (A-06 storage)."""
    from numo9.files.storage import check_key, signed_key_url

    check_key(stub.organisation, stub.file_key)
    return signed_key_url(
        stub.file_key, name=stub.file_name, mime="application/pdf", download=download
    )


def stub_link(line: Any, download: bool = True) -> dict[str, Any] | None:
    """The signed URL of a pay-run line's current, ready stub — the source self-service serves
    (registered as ``numo9.people.me_api.register_stub_pdf`` in ``PayrollConfig.ready``; the
    caller has already checked the line is the employee's own). ``None`` without a ready stub."""
    stub = (
        PayStub.objects.filter(line=line, is_current=True, status=PayStubStatus.READY)
        .exclude(file_key="")
        .select_related("organisation")
        .first()
    )
    if stub is None:
        return None
    signed = stub_file_url(stub, download=download)
    return {
        "url": signed.url,
        "expires_at": signed.expires_at.isoformat(),
        "name": stub.file_name,
        "version": stub.version,
    }


def current_stubs(worker: Any) -> models.QuerySet[PayStub]:
    """The worker's current, ready stubs, newest pay date first — what self-service lists (M-06
    reads this; the employee scope is its own)."""
    return (
        PayStub.objects.filter(worker=worker, is_current=True, status=PayStubStatus.READY)
        .select_related("run")
        .order_by("-run__pay_date", "-run__sequence")
    )


__all__ = [
    "CHUNK_SIZE",
    "JOB",
    "StubsRefused",
    "current_stubs",
    "dispatch",
    "finish",
    "on_run_saved",
    "prepare",
    "render_chunk",
    "reissue",
    "retry_failed",
    "start_generation",
    "stub_file_url",
    "stub_link",
]
