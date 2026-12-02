"""The capture pipeline (E-05-T04): document → provider → fields of the capture item.

- ``job_for(document)`` — the document's live capture item, made ``queued`` when it has none;
- ``run(job)`` — reads the document's bytes, asks the provider chosen for the organisation
  (``providers.for_organisation``), keeps the raw result and duration, and writes one
  ``ExtractedField`` per proposed field (``analysis.analyse``); the job ends ``done``. An
  ``ExtractionError`` ends it ``failed`` with the error's code ("Read failed — enter manually") —
  or is raised again for the background job to retry when ``retry`` and tries remain (T11).

Nothing here creates a bill: a capture item is only a proposal until a person confirms (T14).
Logs carry ids, statuses, durations and counts only (ADR-0012 rule 5).
"""

from __future__ import annotations

import datetime as dt
import logging
import time
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.files import storage
from numo9.files.models import Document

from . import providers
from .analysis import FIELDS, Proposal, analyse
from .models import ExtractedField, ExtractionJob, FieldSource, JobStatus
from .periods import tag
from .providers.base import ExtractionError, ExtractionResult
from .security import check_bytes, check_document

logger = logging.getLogger("numo9.capture")

SOURCES = {"text_layer": FieldSource.TEXT_LAYER, "ocr": FieldSource.OCR}


def job_for(document: Document, *, user: Any = None) -> ExtractionJob:
    job: ExtractionJob | None = ExtractionJob.objects.filter(
        document=document, deleted_at__isnull=True
    ).first()
    if job is None:
        job = ExtractionJob(organisation=document.organisation, document=document, created_by=user)
        job.save()
    return job


def _day(text: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _confidence(value: float) -> Decimal:
    return Decimal(str(max(0.0, min(1.0, value)))).quantize(Decimal("0.001"))


def store(job: ExtractionJob, result: ExtractionResult, proposal: Proposal) -> ExtractionJob:
    """Write the proposal's fields (replacing any earlier reading's) and the job's summary."""
    job.fields.all().delete()
    default_source = SOURCES.get(result.source, FieldSource.PROVIDER)
    scores = []
    order = {name: i for i, name in enumerate(FIELDS)}
    for name, candidate in sorted(
        proposal.fields.items(), key=lambda item: order.get(item[0], len(order))
    ):
        confidence = _confidence(candidate.confidence)
        source = proposal.extra.get("sources", {}).get(name, default_source)
        ExtractedField(
            organisation=job.organisation,
            job=job,
            name=name,
            value=candidate.value,
            raw_text=candidate.raw_text[:300],
            confidence=confidence,
            bbox=candidate.box.as_dict() if candidate.box else None,
            source=source,
            position=order.get(name, len(order)),
        ).save()
        scores.append(confidence)
    job.min_confidence = min(scores) if scores else Decimal("0")
    found = proposal.extra.get("supplier_match")
    job.supplier = getattr(found, "contact", None)
    job.supplier_match = getattr(found, "by", "") or ""
    job.lines = proposal.lines
    job.notes = list(dict.fromkeys(proposal.notes))
    return job


def run(job: ExtractionJob, *, final_try: bool = True) -> ExtractionJob:
    """Read the job's document (module docstring)."""
    document = job.document
    provider, choice_notes = providers.for_organisation(job.organisation)
    job.provider = provider.key
    job.status = JobStatus.RUNNING
    job.attempts += 1
    job.started_at = timezone.now()
    job.error_code = ""
    job.save(update_fields=["provider", "status", "attempts", "started_at", "error_code"])
    started = time.monotonic()
    try:
        check_document(document)
        data = storage.open_object(document.file_key).read()
        check_bytes(document, data)
        result = provider.extract(data, document.mime, name=document.name)
    except ExtractionError as error:
        job.duration_ms = int((time.monotonic() - started) * 1000)
        if error.retry and not final_try:
            job.status = JobStatus.QUEUED
            job.error_code = error.code
            job.save(update_fields=["status", "error_code", "duration_ms", "updated_at"])
            logger.warning(
                "capture.read.retry", extra={"capture": job.as_log(), "error": error.code}
            )
            raise
        return fail(job, error.code)
    result.notes = [*choice_notes, *result.notes]
    proposal = analyse(result, job.organisation)
    with transaction.atomic():
        store(job, result, proposal)
        job.document_date = _day(proposal.value("date"))
        job.currency = proposal.value("currency")[:3]
        tag(job.document, job.document_date)
        job.raw_result = {
            **result.as_json(),
            "checks": proposal.extra.get("checks", {}),
            "supplier": proposal.extra.get("supplier", {}),
            "language": proposal.extra.get("language", ""),
            "tax": proposal.extra.get("tax", {}),
        }
        job.status = JobStatus.DONE
        job.finished_at = timezone.now()
        job.duration_ms = int((time.monotonic() - started) * 1000)
        job.save()
    logger.info(
        "capture.read.done", extra={"capture": job.as_log(), "fields": len(proposal.fields)}
    )
    return job


def requeue(job: ExtractionJob, code: str) -> ExtractionJob:
    """A try failed and another will follow (A-08 retry): the item waits, ``queued``."""
    job.status = JobStatus.QUEUED
    job.error_code = code
    job.save(update_fields=["status", "error_code", "duration_ms", "updated_at"])
    logger.warning("capture.read.retry", extra={"capture": job.as_log(), "error": code})
    return job


def retry(job: ExtractionJob, *, user: Any = None) -> ExtractionJob:
    """ "Try again" on a failed item: back to ``queued`` and read again in the background."""
    from .tasks import start_reading

    job.status = JobStatus.QUEUED
    job.error_code = ""
    job.finished_at = None
    job.save(update_fields=["status", "error_code", "finished_at", "updated_at"])
    start_reading(job, user=user)
    return job


def fail(job: ExtractionJob, code: str) -> ExtractionJob:
    """End the job "Read failed — enter manually": the item stays in the inbox, form empty."""
    job.status = JobStatus.FAILED
    job.error_code = code
    job.finished_at = timezone.now()
    job.min_confidence = Decimal("0")
    job.save()
    logger.warning("capture.read.failed", extra={"capture": job.as_log(), "error": code})
    return job
