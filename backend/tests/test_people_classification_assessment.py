"""N-11-T03 — ClassificationAssessment + FactorAnswer + evidence attachments (A-06).

Acceptance: the migration applies (the models are usable). Also: a draft against the factor set in
force, one draft per worker (database and service), answers recorded / replaced / cleared with the
note scrubbed, questions of another set or unknown answers refused, progress per factor, evidence
attached as A-06 documents (twice = one link; quarantined refused), a determined assessment is
locked (answers and evidence), the determination check and one determination per worker and day
in the database, organisation scoping and forced RLS, audit events without SIN digits.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.files.models import Document, DocumentStatus
from numo9.i18n.errors import CatalogueError
from numo9.people import classification
from numo9.people.classification_models import (
    AssessmentStatus,
    ClassificationAssessment,
    ClassificationFactorSet,
    Factor,
    FactorAnswer,
    FactorQuestion,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def ravi(org: Organisation) -> Any:
    return worker(org, legal_first_name="Ravi", legal_last_name="Singh", email="ravi@example.ca")


def code(error: ValidationError, field: str) -> str:
    return str(error.error_dict[field][0].code)


def document(org: Organisation, name: str = "Services agreement 2026.pdf", **fields: Any) -> Any:
    return Document.objects.create(
        organisation=org,
        file_key=f"org/{name}",
        name=name,
        mime="application/pdf",
        size=214_000,
        status=fields.pop("status", DocumentStatus.CLEAN),
        **fields,
    )


def determine_raw(assessment: ClassificationAssessment, day: dt.date) -> None:
    """Mark determined directly (the service is N-11-T05)."""
    assessment.status = AssessmentStatus.DETERMINED
    assessment.determination = "contractor"
    assessment.treatment = "no_withholding"
    assessment.effective_from = day
    assessment.reason = "Signed services agreement"
    assessment.determined_at = timezone.now()
    assessment.save()


def test_draft_answers_progress_and_one_draft(org: Organisation, ravi: Any) -> None:
    with org_context(org):
        draft = classification.start_assessment(ravi)
        assert draft.status == AssessmentStatus.DRAFT
        assert draft.factor_set == ClassificationFactorSet.objects.get(code="cra", version=1)
        assert classification.start_assessment(ravi) == draft  # one draft per worker
        classification.answer(draft, "intention_agreement", "yes")
        classification.answer(draft, "control_how", "yes", note="Dispatch assigns routes")
        row = classification.answer(draft, "control_how", "no")  # replaces
        assert row.answer == "no" and row.note == ""
        progress = classification.progress(draft)
        assert (progress.answered, progress.total, progress.complete) == (2, 19, False)
        assert [(f.code, f.answered, f.total) for f in progress.factors][:3] == [
            ("intention", 1, 3),
            ("control", 1, 4),
            ("tools", 0, 3),
        ]
        classification.clear_answer(draft, "intention_agreement")
        assert classification.progress(draft).answered == 1
        assert FactorAnswer.objects.filter(assessment=draft).count() == 2  # soft-deleted kept
        with transaction.atomic(), pytest.raises(IntegrityError):
            ClassificationAssessment.objects.create(
                organisation=org, worker=ravi, factor_set=draft.factor_set
            )


def test_refused_answers_and_scrubbed_note(org: Organisation, ravi: Any) -> None:
    with org_context(org):
        draft = classification.start_assessment(ravi)
        with pytest.raises(ValidationError) as unknown:
            classification.answer(draft, "control_how", "maybe")
        assert code(unknown.value, "answer") == "people.classification.answer"
        with pytest.raises(ValidationError) as other:
            classification.answer(draft, "no_such_question", "yes")
        assert code(other.value, "question") == "people.classification.question_set"
        other_set = ClassificationFactorSet.objects.create(
            code="x", version=1, name="X", effective_from=D(2026, 1, 1), source="x"
        )
        factor = Factor.objects.create(
            factor_set=other_set, code="a", position=1, title="A", guidance="g"
        )
        foreign = FactorQuestion.objects.create(
            factor=factor,
            code="q",
            position=1,
            text="Q?",
            yes_indicates="neither",
            no_indicates="neither",
        )
        with pytest.raises(ValidationError) as wrong_set:
            classification.answer(draft, foreign, "yes")
        assert code(wrong_set.value, "question") == "people.classification.question_set"
        row = classification.answer(
            draft, "risk_expenses", "yes", note="Paid to SIN 046 454 286 account"
        )
        assert "046" not in row.note and "[REDACTED]" in row.note


def test_evidence_is_an_a06_attachment(org: Organisation, ravi: Any) -> None:
    with org_context(org):
        draft = classification.start_assessment(ravi)
        row = classification.answer(draft, "intention_agreement", "yes")
        agreement = document(org)
        link = classification.attach_evidence(row, agreement)
        assert classification.attach_evidence(row, agreement) == link  # once per record
        assert link.record_type == "people.FactorAnswer"
        assert [a.document for a in classification.evidence(row)] == [agreement]
        infected = document(org, "virus.pdf", status=DocumentStatus.INFECTED)
        with pytest.raises(CatalogueError):  # A-06 refuses quarantined files
            classification.attach_evidence(row, infected)
        assert len(classification.evidence(row)) == 1


def test_a_determined_assessment_is_locked(org: Organisation, ravi: Any) -> None:
    with org_context(org):
        draft = classification.start_assessment(ravi)
        row = classification.answer(draft, "intention_agreement", "yes")
        determine_raw(draft, D(2026, 7, 1))
        for call in (
            lambda: classification.answer(draft, "control_how", "yes"),
            lambda: classification.clear_answer(draft, "intention_agreement"),
            lambda: classification.attach_evidence(row, document(org)),
        ):
            with pytest.raises(ValidationError) as error:
                call()
            assert code(error.value, "assessment") == "people.classification.assessment_locked"
        row.refresh_from_db()
        row.answer = "no"
        with pytest.raises(ValidationError):
            row.save()
        # A new draft may start once the earlier one is determined (reassessment).
        assert classification.start_assessment(ravi) != draft


def test_database_rules_for_determinations(org: Organisation, ravi: Any) -> None:
    with org_context(org):
        first = classification.start_assessment(ravi)
        with transaction.atomic(), pytest.raises(IntegrityError):
            ClassificationAssessment.objects.filter(pk=first.pk).update(status="determined")
        determine_raw(first, D(2026, 7, 1))
        second = classification.start_assessment(ravi)
        with transaction.atomic(), pytest.raises(IntegrityError):
            determine_raw(second, D(2026, 7, 1))  # same worker, same day


def test_organisation_scoping_rls_and_audit(org: Organisation, ravi: Any) -> None:
    other = Organisation.objects.create(name="Other Co.")
    with org_context(org):
        draft = classification.start_assessment(ravi)
        classification.answer(draft, "control_how", "yes", note="Call 046 454 286")
    with org_context(other):
        assert not ClassificationAssessment.objects.exists()
        assert not FactorAnswer.objects.exists()
    for table in ("people_classificationassessment", "people_factoranswer"):
        assert rls_flags(table) == (True, True)
    with org_context(org):
        events = AuditEvent.objects.filter(object_type="people.FactorAnswer")
        assert events.filter(action="people.factoranswer.created").count() == 1
        assert "046 454 286" not in str(list(events.values_list("changes", flat=True)))
        assert AuditEvent.objects.filter(action="people.classificationassessment.created").exists()


def test_archived_worker_and_no_published_set(org: Organisation, ravi: Any) -> None:
    with org_context(org):
        ClassificationFactorSet.objects.filter(code="cra").update(effective_from=D(2099, 1, 1))
        with pytest.raises(ValidationError) as none:
            classification.start_assessment(ravi)
        assert code(none.value, "factor_set") == "people.classification.no_set"
        ravi.soft_delete()
        with pytest.raises(ValidationError) as archived:
            classification.start_assessment(ravi)
        assert code(archived.value, "worker") == "people.classification.worker_archived"
