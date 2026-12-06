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

Determination (N-11-T05) — ``determine(assessment, outcome, effective_from, reason, user)``: the
tool suggests, **a user decides**. The person (required), the outcome (employee / contractor), the
effective date (not before the first day of employment, after the latest determination — earlier
ones are never rewritten), and a reason (required, scrubbed) are stored with the suggestion at the
time (recomputed from the answers; every factor must have an answer) and the type in force the day
before (``previous_type``). The treatment follows the outcome (employee → statutory deductions and
a T4; contractor → no withholding, T4A box 048). The audit log gets ``people.classification.
determined`` on the worker (outcome, treatment, date, previous type, suggestion and whether the
choice differs from it, factor-set version, reason) besides the assessment's own field diff.
A contractor determination sets the T4A flag of the worker's linked contact (``flag_t4a_contact``,
N-11-T06). ``Worker.type`` follows the determination in force today (``sync_worker_type``); a
future-dated
determination changes it from its day — payroll never relies on it but reads
``payroll_treatment(worker, pay_date)`` (``type_on`` the pay date). Year-to-date amounts stay
with the same ``Worker`` row: a reclassification changes no earlier record.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.service import record
from numo9.security.scrubbing import scrub_text

from .classification_models import (
    Answer,
    AssessmentStatus,
    ClassificationAssessment,
    ClassificationFactorSet,
    FactorAnswer,
    FactorQuestion,
    FactorSetStatus,
    Suggestion,
    Treatment,
    current_set,
)
from .models import EmploymentPeriod, PeopleError, Worker, WorkerType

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


# ---- Determination (N-11-T05) --------------------------------------------------------------------

DETERMINED = "people.classification.determined"
REASON_MAX = 2000
TREATMENT_FOR: dict[str, str] = {
    WorkerType.EMPLOYEE: Treatment.STATUTORY,
    WorkerType.CONTRACTOR: Treatment.NO_WITHHOLDING,
}


@dataclass(frozen=True)
class PayrollTreatment:
    """What payroll does for a worker on a pay date — the seam N-02 / N-04 / N-08 read
    (``payroll_treatment(worker, pay_date)``)."""

    code: str
    worker_type: str
    withhold_cpp_qpp: bool
    withhold_ei: bool
    withhold_income_tax: bool
    slip: str  # "T4" or "T4A"
    t4a_box: str  # "048" (fees for services) for contractors
    regular_run_allowed: bool


def _treatment(worker_type: str) -> PayrollTreatment:
    if worker_type == WorkerType.CONTRACTOR:
        return PayrollTreatment(
            Treatment.NO_WITHHOLDING, worker_type, False, False, False, "T4A", "048", False
        )
    return PayrollTreatment(Treatment.STATUTORY, worker_type, True, True, True, "T4", "", True)


def determinations(worker: Worker) -> models.QuerySet[ClassificationAssessment]:
    """The worker's determinations, latest effective date first (the history timeline)."""
    return ClassificationAssessment.objects.filter(
        worker=worker, status=AssessmentStatus.DETERMINED, deleted_at__isnull=True
    ).order_by("-effective_from")


def determination_on(worker: Worker, day: dt.date) -> ClassificationAssessment | None:
    found: ClassificationAssessment | None = (
        determinations(worker).filter(effective_from__lte=day).first()
    )
    return found


def type_on(worker: Worker, day: dt.date) -> str:
    """The worker type in force on ``day``: the determination then in force; before the first
    determination, the type it replaced; with none, the hire record's ``Worker.type``."""
    found = determination_on(worker, day)
    if found is not None:
        return found.determination
    first = determinations(worker).order_by("effective_from").first()
    if first is not None and first.previous_type:
        return first.previous_type
    return worker.type


def payroll_treatment(worker: Worker, day: dt.date) -> PayrollTreatment:
    """The source-deduction treatment in force on a pay date (employee: CPP/QPP, EI and income
    tax withheld, T4; contractor: nothing withheld, T4A box 048, no regular pay run)."""
    return _treatment(type_on(worker, day))


def sync_worker_type(worker: Worker, today: dt.date | None = None) -> Worker:
    """Keep ``Worker.type`` equal to the type in force today (lists, badges, filters)."""
    current = type_on(worker, today or timezone.localdate())
    if worker.type != current:
        worker.type = current
        worker.save(update_fields=["type", "updated_at"])
    return worker


def flag_t4a_contact(worker: Worker, day: dt.date) -> bool:
    """N-11-T06: a worker paid as a contractor on ``day`` (``payroll_treatment`` → slip T4A)
    with a linked contact (B-01) gets the contact's T4A flag set — their fees are reported on a T4A
    (box 048) from the contact's bills. The flag is never cleared here: a T4A may still be due for
    the payments of the year before a reclassification back to employee. Returns True when the
    flag was set now (the contact's own audit records the change)."""
    if worker.contact_id is None or payroll_treatment(worker, day).slip != "T4A":
        return False
    from numo9.contacts.models import Contact

    contact = Contact.objects.filter(pk=worker.contact_id).first()
    if contact is None or contact.t4a_flag:
        return False
    contact.t4a_flag = True
    contact.save(update_fields=["t4a_flag", "updated_at"])
    return True


def _first_day(worker: Worker) -> dt.date:
    """The first day of employment (rehires keep earlier periods)."""
    starts: list[dt.date] = list(
        EmploymentPeriod.objects.filter(worker=worker).values_list("start_date", flat=True)
    )
    first: dt.date = min([worker.hire_date, *starts])
    return first


@transaction.atomic
def determine(
    assessment: ClassificationAssessment,
    outcome: str,
    effective_from: dt.date,
    reason: str,
    user: Any,
    *,
    ip: str | None = None,
    today: dt.date | None = None,
) -> ClassificationAssessment:
    """A user's determination (the tool only suggests): stores the outcome, its treatment, the
    effective date and the reason with the suggestion at the time, audits it, and updates the
    worker type in force today."""
    from .classification_engine import apply_suggestion

    if not getattr(user, "is_authenticated", False):
        raise PeopleError.on(
            "determined_by",
            _("A person must confirm the determination: the tool only suggests."),
            "people.classification.user_required",
        )
    assessment = ClassificationAssessment.objects.select_for_update().get(pk=assessment.pk)
    if assessment.locked:
        raise locked_error()
    worker = Worker.objects.select_for_update().get(pk=assessment.worker_id)
    errors: dict[str, list[ValidationError]] = {}

    def refuse(field: str, message: Any, code: str, **params: Any) -> None:
        errors.setdefault(field, []).append(
            ValidationError(message, code=code, params=params or None)
        )

    if outcome not in WorkerType.values:
        refuse(
            "determination", _("Choose employee or contractor."), "people.classification.outcome"
        )
    clean_reason = scrub_text((reason or "").strip())[:REASON_MAX]
    if not clean_reason:
        refuse(
            "reason",
            _("Give the reason for the determination: it is kept with it."),
            "people.classification.reason_required",
        )
    if effective_from is None:
        refuse("effective_from", _("Enter the effective date."), "people.classification.date")
    else:
        first = _first_day(worker)
        if effective_from < first:
            refuse(
                "effective_from",
                _("A determination can't start before the hire date (%(hire)s)."),
                "people.classification.before_hire",
                hire=first.isoformat(),
            )
        latest = determinations(worker).first()
        if latest is not None and latest.effective_from and effective_from <= latest.effective_from:
            refuse(
                "effective_from",
                _(
                    "A new determination starts after the latest one (%(start)s): earlier "
                    "determinations are never rewritten."
                ),
                "people.classification.backdated",
                start=latest.effective_from.isoformat(),
            )
    result = apply_suggestion(assessment)
    if result.missing_factors:
        refuse(
            "answers",
            _("Answer at least one question of each factor first: %(factors)s."),
            "people.classification.incomplete",
            factors=", ".join(
                r.factor_title for r in result.rationale if r.factor in result.missing_factors
            ),
        )
    if errors:
        raise PeopleError(errors)
    previous = type_on(worker, effective_from - dt.timedelta(days=1))
    assessment.status = AssessmentStatus.DETERMINED
    assessment.determination = outcome
    assessment.treatment = TREATMENT_FOR[outcome]
    assessment.effective_from = effective_from
    assessment.previous_type = previous
    assessment.reason = clean_reason
    assessment.determined_by = user
    assessment.determined_at = timezone.now()
    assessment.save()
    differs = not (
        (outcome == WorkerType.EMPLOYEE and result.outcome == Suggestion.EMPLOYEE_LEANING)
        or (outcome == WorkerType.CONTRACTOR and result.outcome == Suggestion.CONTRACTOR_LEANING)
    )
    record(
        DETERMINED,
        obj=worker,
        meta={
            "assessment": str(assessment.public_id),
            "determination": outcome,
            "treatment": assessment.treatment,
            "effective_from": effective_from.isoformat(),
            "previous_type": previous,
            "suggestion": result.outcome,
            "differs_from_suggestion": differs,
            "factor_set": f"{assessment.factor_set.code} v{assessment.factor_set.version}",
            "reason": clean_reason,
        },
        actor=user,
        ip=ip,
    )
    sync_worker_type(worker, today)
    flag_t4a_contact(worker, effective_from)
    return assessment
