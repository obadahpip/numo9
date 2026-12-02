"""E-05-T04 — ExtractionProvider interface + fixture provider for tests.

Acceptance: the fixture provider drives the full flow in CI — a document of the inbox is read, the
raw result and duration are kept and every proposed field is stored with its confidence and region;
a provider error ends the item "Read failed". Also: the interface (Protocol), the registry, words
grouped into lines, the raw-result JSON round trip.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.capture import pipeline, providers
from numo9.capture.models import ExtractionJob, JobStatus
from numo9.capture.providers.base import (
    Box,
    Candidate,
    ExtractionProvider,
    ExtractionResult,
    PasswordProtected,
    ProviderTimeout,
    Word,
    group_lines,
)
from numo9.capture.providers.fixture import FixtureProvider
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import document

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def fixture_provider(settings: Any) -> Iterator[FixtureProvider]:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    provider = providers.get("fixture")
    assert isinstance(provider, FixtureProvider)
    provider.reset()
    yield provider
    provider.reset()


def word(text: str, x0: float, y0: float, *, page: int = 1, conf: float = 1.0) -> Word:
    return Word(text, Box(page, x0, y0, x0 + 0.05 * len(text) / 4, y0 + 0.02), conf)


RECEIPT = ExtractionResult(
    provider="fixture",
    source="provider",
    quality=0.97,
    words=[word("TOTAL", 0.1, 0.6), word("56.50", 0.8, 0.601)],
    fields={
        "total": Candidate("total", "56.50", 0.97, Box(1, 0.1, 0.6, 0.9, 0.62), "TOTAL 56.50"),
        "date": Candidate("date", "2026-11-14", 0.95, Box(1, 0.6, 0.2, 0.8, 0.22)),
        "not_a_field": Candidate("not_a_field", "x", 0.99),
    },
)


def test_the_interface_and_the_registry(fixture_provider: FixtureProvider) -> None:
    assert isinstance(fixture_provider, ExtractionProvider)
    assert "fixture" in providers.registered()
    with pytest.raises(providers.UnknownProvider):
        providers.get("nope")
    provider, notes = providers.for_organisation(None)
    assert provider is fixture_provider and notes == []


def test_the_fixture_provider_drives_the_full_flow(
    org: Organisation, s3: str, fixture_provider: FixtureProvider
) -> None:
    data = b"%PDF-1.4 staples receipt"
    fixture_provider.prepare(data, RECEIPT)
    item = document(org, "staples-4821.pdf", data, store=True)
    with org_context(org):
        job = pipeline.run(pipeline.job_for(item))
        job.refresh_from_db()
        fields = job.field_map()
    assert (job.status, job.provider, job.attempts) == (JobStatus.DONE, "fixture", 1)
    assert job.duration_ms is not None and job.finished_at is not None
    assert set(fields) == {"date", "total", "currency"}  # unknown names are not fields
    assert fields["total"].value == "56.50" and fields["total"].confidence == Decimal("0.970")
    assert fields["total"].bbox == {"page": 1, "x0": 0.1, "y0": 0.6, "x1": 0.9, "y1": 0.62}
    assert fields["date"].position < fields["total"].position  # form order
    assert job.min_confidence == Decimal("0.900")  # the currency (CAD by default)
    assert job.raw_result["words"][0][0] == "TOTAL"
    assert ExtractionResult.from_json(job.raw_result).fields["total"].value == "56.50"


def test_a_json_described_document_is_read_as_written(
    org: Organisation, s3: str, fixture_provider: FixtureProvider
) -> None:
    data = (
        b"%PDF-1.4\n"
        + json.dumps(
            {"fields": {"total": {"value": "12.00", "confidence": 0.5, "box": None}}}
        ).encode()
    )
    item = document(org, "r.pdf", data, store=True)
    with org_context(org):
        job = pipeline.run(pipeline.job_for(item))
        assert job.field_map()["total"].band == "low"


def test_nothing_found_is_an_empty_done_item(
    org: Organisation, s3: str, fixture_provider: FixtureProvider
) -> None:
    item = document(org, "blank.pdf", b"%PDF-1.4 blank", store=True)
    with org_context(org):
        job = pipeline.run(pipeline.job_for(item))
        assert job.status == JobStatus.DONE and job.fields.count() == 0
    assert job.min_confidence == 0


def test_a_provider_error_ends_read_failed(
    org: Organisation, s3: str, fixture_provider: FixtureProvider
) -> None:
    data = b"%PDF-1.4 locked"
    fixture_provider.fail(data, PasswordProtected())
    item = document(org, "locked.pdf", data, store=True)
    with org_context(org):
        job = pipeline.run(pipeline.job_for(item))
    assert (job.status, job.error_code) == (JobStatus.FAILED, "capture.read.password")
    assert job.get_status_display() == "Read failed — enter manually"


def test_a_retryable_error_is_raised_while_tries_remain(
    org: Organisation, s3: str, fixture_provider: FixtureProvider
) -> None:
    data = b"%PDF-1.4 slow"
    fixture_provider.fail(data, ProviderTimeout())
    item = document(org, "slow.pdf", data, store=True)
    with org_context(org):
        job = pipeline.job_for(item)
        with pytest.raises(ProviderTimeout):
            pipeline.run(job, final_try=False)
        job.refresh_from_db()
        assert (job.status, job.error_code) == (JobStatus.QUEUED, "capture.read.timeout")
        assert pipeline.run(job).status == JobStatus.FAILED
        assert job.attempts == 2


def test_job_for_reuses_the_live_item(org: Organisation) -> None:
    item = document(org)
    with org_context(org):
        assert pipeline.job_for(item).pk == pipeline.job_for(item).pk
        assert ExtractionJob.objects.count() == 1


def test_words_are_grouped_into_lines() -> None:
    words = [
        word("56.50", 0.8, 0.602),
        word("TOTAL", 0.1, 0.6),
        word("Subtotal", 0.1, 0.55),
        word("50.00", 0.8, 0.551),
        word("Page2", 0.1, 0.1, page=2),
    ]
    lines = group_lines(words)
    assert [line.text for line in lines] == ["Subtotal 50.00", "TOTAL 56.50", "Page2"]
    assert lines[1].page == 1 and lines[2].page == 2
    assert lines[1].box is not None and lines[1].box.x0 == 0.1
