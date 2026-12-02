"""E-05-T03 — ExtractionJob (file, provider, status Queued/Running/Done/Failed, raw result,
duration) + ExtractedField (name, value, confidence, bbox).

Acceptance: the migration applies. Also: defaults, the status / review / confidence checks, one live
job per document, one field of a name per job, confidence bands (High ≥ 0.90, Medium ≥ 0.60), a
confirmed job names its record, tenant scoping and row-level security, and what may be logged.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from numo9.capture.models import (
    ExtractedField,
    ExtractionJob,
    FieldSource,
    JobStatus,
    ReviewStatus,
    band,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import document
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def job_for(org: Organisation, **fields: object) -> ExtractionJob:
    with org_context(org):
        made = ExtractionJob(organisation=org, document=document(org), **fields)
        made.save()
    return made


def test_the_migration_is_applied() -> None:
    executor = MigrationExecutor(connection)
    applied = executor.loader.applied_migrations
    assert ("capture", "0001_capture_jobs") in applied
    assert executor.migration_plan(executor.loader.graph.leaf_nodes("capture")) == []


def test_defaults(org: Organisation) -> None:
    job = job_for(org, provider="fixture")
    assert (job.status, job.review_status, job.attempts) == ("queued", "pending", 0)
    assert job.raw_result == {} and job.notes == [] and job.lines == []
    assert job.duration_ms is None and job.min_confidence is None and job.band == "low"


def test_fields_carry_value_confidence_and_region(org: Organisation) -> None:
    job = job_for(org, status=JobStatus.DONE, duration_ms=412)
    with org_context(org):
        field = ExtractedField.objects.create(
            organisation=org,
            job=job,
            name="total",
            value="56.50",
            raw_text="TOTAL 56.50",
            confidence=Decimal("0.950"),
            bbox={"page": 1, "x0": 0.1, "y0": 0.6, "x1": 0.9, "y1": 0.63},
            source=FieldSource.TEXT_LAYER,
        )
        assert (job.field_map()["total"].bbox or {})["page"] == 1
    assert field.band == "high" and field.corrected is False


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("0.90"), "high"),
        (Decimal("0.899"), "medium"),
        (Decimal("0.60"), "medium"),
        (Decimal("0.599"), "low"),
        (0.0, "low"),
        (None, "low"),
    ],
)
def test_bands(value: object, expected: str) -> None:
    assert band(value) == expected  # type: ignore[arg-type]


def test_an_empty_field_is_low_whatever_its_score(org: Organisation) -> None:
    job = job_for(org)
    with org_context(org):
        field = ExtractedField.objects.create(
            organisation=org, job=job, name="date", value="", confidence=Decimal("0.99")
        )
    assert field.band == "low"


def test_checks(org: Organisation) -> None:
    job = job_for(org)
    with org_context(org):
        for change in ({"status": "lost"}, {"review_status": "maybe"}, {"min_confidence": 2}):
            with transaction.atomic(), pytest.raises(IntegrityError):
                ExtractionJob.objects.filter(pk=job.pk).update(**change)
        # confirmed without the record it became
        with transaction.atomic(), pytest.raises(IntegrityError):
            ExtractionJob.objects.filter(pk=job.pk).update(review_status=ReviewStatus.CONFIRMED)
        with transaction.atomic(), pytest.raises(IntegrityError):
            ExtractedField.objects.create(
                organisation=org, job=job, name="x", confidence=Decimal("1.5")
            )


def test_one_live_job_per_document_and_one_field_per_name(org: Organisation) -> None:
    job = job_for(org)
    with org_context(org):
        with transaction.atomic(), pytest.raises(IntegrityError):
            ExtractionJob.objects.create(organisation=org, document=job.document)
        ExtractedField.objects.create(organisation=org, job=job, name="date")
        with transaction.atomic(), pytest.raises(IntegrityError):
            ExtractedField.objects.create(organisation=org, job=job, name="date")
        job.soft_delete()
        again = ExtractionJob.objects.create(organisation=org, document=job.document)
    assert again.pk != job.pk


def test_scoped_to_the_organisation_and_row_level_security(org: Organisation) -> None:
    other = Organisation.objects.create(name="Other Co.")
    job_for(org)
    job_for(other)
    with org_context(org):
        assert ExtractionJob.objects.count() == 1
    assert rls_flags("capture_extractionjob") == (True, True)
    assert rls_flags("capture_extractedfield") == (True, True)
    with org_context(org), ordinary_role():
        assert raw_count("capture_extractionjob") == 1


def test_the_log_view_has_no_document_content(org: Organisation) -> None:
    job = job_for(org, provider="onserver", raw_result={"text": "STAPLES 56.50"})
    logged = job.as_log()
    assert set(logged) == {
        "capture_job",
        "document",
        "provider",
        "status",
        "attempts",
        "duration_ms",
    }
    assert "STAPLES" not in str(logged)
