"""Worker classification — assessments (N-11-T03).

- ``start_assessment(worker, factor_set=None, user=None)`` — a draft against the factor set in
  force today (``current_set``) or the one given; a worker has at most one draft, so an existing
  draft is returned instead of a second one;
- ``answer(assessment, question, value, note="")`` — records or replaces the answer to one
  question (``yes`` / ``no`` / ``not_sure``); the note is scrubbed of SIN / bank shapes;
- ``clear_answer(assessment, question)`` — removes an answer (soft delete) while the draft is open;
- ``attach_evidence(answer, document, user=None)`` / ``evidence(answer)`` — evidence files are
  A-06 attachments on the answer (virus-scanned documents of the organisation; quarantined files
  refused by A-06); refused once the assessment is determined;
- ``progress(assessment)`` — answered / total, overall and per factor (the questionnaire's rail).

Determined assessments are read-only (``people.classification.assessment_locked``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.security.scrubbing import scrub_text

from .classification_models import (
    Answer,
    AssessmentStatus,
    ClassificationAssessment,
    ClassificationFactorSet,
    FactorAnswer,
    FactorQuestion,
    FactorSetStatus,
    current_set,
)
from .models import PeopleError, Worker

EVIDENCE_RECORD = "people.FactorAnswer"


def locked_error() -> PeopleError:
    return PeopleError.on(
        "assessment",
        _("This assessment is determined: start a new assessment to change answers."),
        "people.classification.assessment_locked",
    )


def draft_of(worker: Worker) -> ClassificationAssessment | None:
    found: ClassificationAssessment | None = ClassificationAssessment.objects.filter(
        worker=worker, status=AssessmentStatus.DRAFT, deleted_at__isnull=True
    ).first()
    return found


@transaction.atomic
def start_assessment(
    worker: Worker, factor_set: ClassificationFactorSet | None = None, user: Any = None
) -> ClassificationAssessment:
    if worker.deleted_at is not None:
        raise PeopleError.on(
            "worker", _("This worker is archived."), "people.classification.worker_archived"
        )
    existing = draft_of(worker)
    if existing is not None:
        return existing
    factor_set = factor_set or current_set()
    if factor_set is None or factor_set.status != FactorSetStatus.PUBLISHED:
        raise PeopleError.on(
            "factor_set",
            _("No published classification factor set is in force."),
            "people.classification.no_set",
        )
    created: ClassificationAssessment = ClassificationAssessment.objects.create(
        organisation_id=worker.organisation_id,
        worker=worker,
        factor_set=factor_set,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    return created


def _question(
    assessment: ClassificationAssessment, question: FactorQuestion | str
) -> FactorQuestion:
    if isinstance(question, FactorQuestion):
        return question
    found = assessment.factor_set.questions().filter(code=question).first()
    if found is None:
        raise PeopleError.on(
            "question",
            _("This question isn't part of the assessment's factor set."),
            "people.classification.question_set",
        )
    return found


@transaction.atomic
def answer(
    assessment: ClassificationAssessment,
    question: FactorQuestion | str,
    value: str,
    note: str = "",
) -> FactorAnswer:
    if assessment.locked:
        raise locked_error()
    if value not in Answer.values:
        raise PeopleError.on(
            "answer", _("Answer Yes, No or Not sure."), "people.classification.answer"
        )
    asked = _question(assessment, question)
    row = FactorAnswer.objects.filter(
        assessment=assessment, question=asked, deleted_at__isnull=True
    ).first()
    if row is None:
        row = FactorAnswer(
            organisation_id=assessment.organisation_id, assessment=assessment, question=asked
        )
    row.answer = value
    # Free text: a SIN or bank number typed here is never stored (M-01-T07).
    row.note = scrub_text(note or "")[:1000]
    row.full_clean()
    row.save()
    return row


@transaction.atomic
def clear_answer(assessment: ClassificationAssessment, question: FactorQuestion | str) -> None:
    if assessment.locked:
        raise locked_error()
    asked = _question(assessment, question)
    for row in FactorAnswer.objects.filter(
        assessment=assessment, question=asked, deleted_at__isnull=True
    ):
        row.soft_delete()


def answers(assessment: ClassificationAssessment) -> list[FactorAnswer]:
    return list(
        FactorAnswer.objects.filter(assessment=assessment, deleted_at__isnull=True).select_related(
            "question__factor"
        )
    )


def attach_evidence(row: FactorAnswer, document: Any, user: Any = None) -> Any:
    """Attach an A-06 document to the answer as evidence (returns the ``Attachment``)."""
    from numo9.files.attachments import attach

    if row.assessment.locked:
        raise locked_error()
    return attach(document, EVIDENCE_RECORD, row.public_id, user=user)


def evidence(row: FactorAnswer) -> list[Any]:
    from numo9.files.attachments import attachments_of

    return list(attachments_of(EVIDENCE_RECORD, row.public_id))


@dataclass(frozen=True)
class FactorProgress:
    code: str
    title: str
    answered: int
    total: int


@dataclass(frozen=True)
class Progress:
    answered: int
    total: int
    factors: list[FactorProgress]

    @property
    def complete(self) -> bool:
        return self.answered == self.total


def progress(assessment: ClassificationAssessment) -> Progress:
    done = {a.question_id for a in answers(assessment)}
    factors = []
    for factor in assessment.factor_set.factors.prefetch_related("questions"):
        ids = [q.pk for q in factor.questions.all()]
        factors.append(
            FactorProgress(factor.code, factor.title, sum(1 for i in ids if i in done), len(ids))
        )
    return Progress(
        answered=sum(f.answered for f in factors),
        total=sum(f.total for f in factors),
        factors=factors,
    )
