"""Background reading of documents (E-05-T11): a Celery job per document on the ``io`` queue.

When the A-06 inbox has scanned a file clean (``files.scanning.ON_CLEAN``), ``queue_reading``
makes its capture item (``queued``) and starts ``read_document`` — PDFs and images only (the
types a bill can be read from), never twice for the same item and attempt.

``read_document`` runs the pipeline under the A-08 job runtime (``atomic = False``: the item's
state is saved as it goes):

- a provider timeout (Tesseract's per-page limit, or the task's soft time limit
  ``SOFT_TIME_LIMIT``) or an unavailable engine is retried with backoff (A-08-T04) up to
  ``MAX_RETRIES`` times — the item stays ``queued`` meanwhile;
- the last try failing, or an error retrying can't help (a password-protected PDF), ends the
  item **"Read failed — enter manually"** (``failed`` + the error code): it stays in the inbox and
  the review screen offers an empty form and "Try again" (``retry``).
"""

from __future__ import annotations

import logging
from typing import Any

from celery.exceptions import SoftTimeLimitExceeded

from numo9.jobs.queues import IO
from numo9.jobs.runtime import current_job, org_job, start_job

logger = logging.getLogger("numo9.capture")

MAX_RETRIES = 3
SOFT_TIME_LIMIT = 300
TIME_LIMIT = 360
#: The A-06 types a bill can be read from.
READABLE = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/tiff", "image/heic", "image/heif"}
)


@org_job(
    name="numo9.capture.read_document",
    queue=IO,
    max_retries=MAX_RETRIES,
    soft_time_limit=SOFT_TIME_LIMIT,
    time_limit=TIME_LIMIT,
    atomic=False,
)
def read_document(*, org_id: str, job_id: str) -> dict[str, Any]:
    """Read one capture item's document (module docstring)."""
    from . import pipeline
    from .models import ExtractionJob, JobStatus
    from .providers.base import ExtractionError, ProviderTimeout

    job = ExtractionJob.objects.select_related("document").filter(public_id=job_id).first()
    if job is None or job.status in (JobStatus.DONE, JobStatus.FAILED):
        return {"skipped": True}  # removed meanwhile, or already read (a redelivery)
    run = current_job()
    final = run is None or run.attempts > run.max_retries
    try:
        done = pipeline.run(job, final_try=final)
    except SoftTimeLimitExceeded as exc:
        if final:
            return {"status": _finished(pipeline.fail(job, ProviderTimeout.code)).status}
        pipeline.requeue(job, ProviderTimeout.code)
        raise ProviderTimeout() from exc
    except ExtractionError:
        raise  # retryable with tries left: pipeline.run put the item back to queued
    except Exception:
        if final:
            return {"status": _finished(pipeline.fail(job, "capture.read.failed")).status}
        pipeline.requeue(job, "capture.read.failed")
        raise
    return {"status": _finished(done).status, "fields": done.fields.count()}


def _finished(job: Any) -> Any:
    """Y-02-T33: the app that uploaded the file is told the reading ended (``notify``); a
    notification problem never fails the reading."""
    from .notify import notify_reading_finished

    try:
        notify_reading_finished(job)
    except Exception:
        logger.exception("capture.notify.failed", extra={"capture": job.as_log()})
    return job


def start_reading(job: Any, *, user: Any = None) -> Any:
    """Start the reading job of a capture item (once per item and attempt)."""
    return start_job(
        read_document,
        organisation=job.organisation,
        key=f"read:{job.public_id}:{job.attempts}",
        created_by=user,
        job_id=str(job.public_id),
    )


def queue_reading(document: Any) -> None:
    """``files.scanning.ON_CLEAN`` hook: a clean PDF or image gets its capture item and is read."""
    from .pipeline import job_for

    if document.mime not in READABLE:
        return
    job = job_for(document)
    if job.status == "queued" and job.attempts == 0:
        start_reading(job)
