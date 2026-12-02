"""E-05-T11 — Celery pipeline on file arrival (A-06 inbound) with timeout / retry and failure
state.

Acceptance: a timeout ends the item "Read failed" — the reader timing out on every try (Tesseract's
limit or the task's soft time limit) is retried with backoff by the A-08 runtime and the last try
leaves the item in the inbox as failed with capture.read.timeout. Also: a file arriving (uploaded
or emailed) and scanned clean is read in the background on the io queue; non-readable types (CSV)
get no item; an error that retrying can't help fails at once; "Try again" reads it again; a
redelivered message reads nothing twice.
"""

from __future__ import annotations

import contextlib
from typing import Any

import pytest
from celery.exceptions import SoftTimeLimitExceeded

from numo9.capture import pipeline, providers
from numo9.capture.models import ExtractionJob, JobStatus
from numo9.capture.providers.base import PasswordProtected, ProviderTimeout
from numo9.capture.providers.fixture import FixtureProvider
from numo9.capture.tasks import MAX_RETRIES, read_document
from numo9.files.models import Document
from numo9.files.tasks import scan_document
from numo9.jobs.models import JobRun
from numo9.jobs.models import JobStatus as RunStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import result_of
from tests.files_helpers import CSV, PDF, FakeClamd, api, owner_of, upload
from tests.job_helpers import deliver

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def fixture_provider(settings: Any) -> Any:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    provider = providers.get("fixture")
    assert isinstance(provider, FixtureProvider)
    provider.reset()
    yield provider
    provider.reset()


def arrive(org: Organisation, name: str, data: bytes, sent: list[dict[str, Any]]) -> Document:
    """Upload, finalise and scan a file the way A-06 does; returns the clean document."""
    response = upload(api(owner_of(org)), org, name, data)
    assert response.status_code == 200, response.json()
    scan = next(m for m in sent if m["task"] == "numo9.files.scan_document")
    deliver(scan_document, scan)
    with org_context(org):
        found: Document = Document.objects.get(public_id=response.json()["id"])
    return found


def reading(sent: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [m for m in sent if m["task"] == "numo9.capture.read_document"]


def test_a_clean_file_is_read_in_the_background(
    org: Organisation, clamd: FakeClamd, sent: list[dict[str, Any]], fixture_provider: Any
) -> None:
    fixture_provider.prepare(PDF, result_of("Staples", "Invoice # 4821", "TOTAL $56.50"))
    document = arrive(org, "staples.pdf", PDF, sent)
    (message,) = reading(sent)
    assert message["queue"] == "io"
    with org_context(org):
        job = ExtractionJob.objects.get(document=document)
    assert job.status == JobStatus.QUEUED
    assert deliver(read_document, message) == {"status": "done", "fields": 4}
    with org_context(org):
        job.refresh_from_db()
        assert job.field_map()["invoice_number"].value == "4821"
    assert job.status == JobStatus.DONE and job.attempts == 1
    # a redelivered message reads nothing twice
    deliver(read_document, message)
    with org_context(org):
        job.refresh_from_db()
    assert job.attempts == 1


def test_files_that_are_not_bills_get_no_item(
    org: Organisation, clamd: FakeClamd, sent: list[dict[str, Any]], fixture_provider: Any
) -> None:
    arrive(org, "bank.csv", CSV, sent)
    assert reading(sent) == []
    with org_context(org):
        assert ExtractionJob.objects.count() == 0


def test_a_timeout_on_every_try_ends_read_failed(
    org: Organisation, clamd: FakeClamd, sent: list[dict[str, Any]], fixture_provider: Any
) -> None:
    fixture_provider.fail(PDF, ProviderTimeout())
    document = arrive(org, "slow.pdf", PDF, sent)
    (message,) = reading(sent)
    with contextlib.suppress(Exception):  # how the retries surface depends on eager Celery
        deliver(read_document, message)
    run = JobRun.platform_runs.get(task_name="numo9.capture.read_document")
    assert run.attempts == MAX_RETRIES + 1  # retried with backoff, then the last try
    assert run.status == RunStatus.SUCCEEDED and run.result == {"status": "failed", "fields": 0}
    with org_context(org):
        job = ExtractionJob.objects.get(document=document)
    assert (job.status, job.error_code) == (JobStatus.FAILED, "capture.read.timeout")
    assert job.get_status_display() == "Read failed — enter manually"
    assert job.review_status == "pending"  # still in the inbox
    assert len(fixture_provider.calls) == MAX_RETRIES + 1


def test_the_soft_time_limit_counts_as_a_timeout(
    org: Organisation,
    clamd: FakeClamd,
    sent: list[dict[str, Any]],
    fixture_provider: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def stuck(*args: Any, **kwargs: Any) -> Any:
        raise SoftTimeLimitExceeded()

    monkeypatch.setattr(fixture_provider, "extract", stuck)
    document = arrive(org, "stuck.pdf", PDF, sent)
    (message,) = reading(sent)
    with contextlib.suppress(Exception):
        deliver(read_document, message)
    with org_context(org):
        job = ExtractionJob.objects.get(document=document)
    assert (job.status, job.error_code) == (JobStatus.FAILED, "capture.read.timeout")


def test_an_error_retrying_cant_help_fails_at_once_and_try_again_reads_again(
    org: Organisation, clamd: FakeClamd, sent: list[dict[str, Any]], fixture_provider: Any
) -> None:
    fixture_provider.fail(PDF, PasswordProtected())
    document = arrive(org, "locked.pdf", PDF, sent)
    (message,) = reading(sent)
    deliver(read_document, message)
    with org_context(org):
        job = ExtractionJob.objects.get(document=document)
    assert (job.status, job.error_code, job.attempts) == (
        JobStatus.FAILED,
        "capture.read.password",
        1,
    )
    fixture_provider.reset()
    fixture_provider.prepare(PDF, result_of("Staples", "TOTAL $5.00"))
    with org_context(org):
        pipeline.retry(job)
        job.refresh_from_db()
    assert job.status == JobStatus.QUEUED and job.error_code == ""
    again = reading(sent)[-1]
    assert again is not message
    deliver(read_document, again)
    with org_context(org):
        job.refresh_from_db()
    assert job.status == JobStatus.DONE and job.attempts == 2
