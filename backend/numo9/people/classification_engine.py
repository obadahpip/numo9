"""Worker classification — the suggestion engine (N-11-T04).

The engine reads the answers of an assessment and says what they **point to**; it never decides
(the user's determination is N-11-T05).

Points: each Yes / No answer *indicates* employee, contractor or neither with a weight (data on
``FactorQuestion``); its points = answer weight × question weight. "Not sure" counts for neither.

Outcome:

- **inconclusive** while a factor of the set has no answer at all (the questionnaire is
  incomplete), or when no answer counts for either side;
- **contractor-leaning** when the contractor points are at least the set's ``lean_threshold``
  share of all points (0.65 in version 1);
- **employee-leaning** when the employee points are;
- **inconclusive** otherwise (neither side clearly ahead).

The **rationale** ("why" list) holds, in questionnaire order, every answer that counted (its
factor, question, side, points and the question's reason sentence), every "Not sure" answer
(kind ``not_sure``, no points) and every factor still without an answer (kind ``missing``). Its
sentences are stored in the factor set's language (English) and translated when shown (N-11-T11).

``suggest(factor_set, answers)`` is pure (``{question code: answer}`` → ``Result``);
``apply_suggestion(assessment)`` computes it from the saved answers and stores it on the draft
assessment (``suggestion``, points, ``rationale``, ``suggested_at``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from .classification_models import (
    Answer,
    ClassificationAssessment,
    ClassificationFactorSet,
    Indicates,
    Suggestion,
)

ANSWER = "answer"
NOT_SURE = "not_sure"
MISSING = "missing"


@dataclass(frozen=True)
class Reason:
    """One line of the "why" list."""

    kind: str  # answer | not_sure | missing
    factor: str
    factor_title: str
    question: str = ""
    question_text: str = ""
    answer: str = ""
    indicates: str = Indicates.NEITHER
    points: int = 0
    reason: str = ""


@dataclass(frozen=True)
class Result:
    outcome: str
    employee_points: int
    contractor_points: int
    threshold: Decimal
    answered: int
    total: int
    rationale: list[Reason] = field(default_factory=list)
    missing_factors: list[str] = field(default_factory=list)

    @property
    def total_points(self) -> int:
        return self.employee_points + self.contractor_points

    def share(self, side: str) -> Decimal | None:
        """The side's share of the points (0.000–1.000), None when nothing counts."""
        if not self.total_points:
            return None
        points = self.contractor_points if side == Indicates.CONTRACTOR else self.employee_points
        return (Decimal(points) / Decimal(self.total_points)).quantize(
            Decimal("0.001"), rounding=ROUND_HALF_UP
        )

    def counted(self) -> list[Reason]:
        return [r for r in self.rationale if r.kind == ANSWER]


def outcome_for(employee: int, contractor: int, threshold: Decimal, complete: bool) -> str:
    total = employee + contractor
    if not complete or total == 0:
        return Suggestion.INCONCLUSIVE
    # Exact comparison: points / total ≥ threshold  ⇔  points ≥ threshold × total.
    if Decimal(contractor) >= threshold * total:
        return Suggestion.CONTRACTOR_LEANING
    if Decimal(employee) >= threshold * total:
        return Suggestion.EMPLOYEE_LEANING
    return Suggestion.INCONCLUSIVE


def suggest(factor_set: ClassificationFactorSet, answers: Mapping[str, str]) -> Result:
    """What ``answers`` (question code → yes / no / not_sure) point to (module docstring)."""
    employee = contractor = answered = total = 0
    rationale: list[Reason] = []
    missing: list[str] = []
    for factor in factor_set.factors.prefetch_related("questions").order_by("position"):
        factor_answered = 0
        for question in factor.questions.all():
            total += 1
            given = answers.get(question.code)
            if given not in Answer.values:
                continue
            answered += 1
            factor_answered += 1
            if given == Answer.NOT_SURE:
                rationale.append(
                    Reason(
                        NOT_SURE,
                        factor.code,
                        factor.title,
                        question.code,
                        question.text,
                        given,
                    )
                )
                continue
            side, points, why = question.indicator(given)
            if side == Indicates.NEITHER or not points:
                continue
            if side == Indicates.EMPLOYEE:
                employee += points
            else:
                contractor += points
            rationale.append(
                Reason(
                    ANSWER,
                    factor.code,
                    factor.title,
                    question.code,
                    question.text,
                    given,
                    side,
                    points,
                    why,
                )
            )
        if not factor_answered:
            missing.append(factor.code)
            rationale.append(Reason(MISSING, factor.code, factor.title))
    threshold = Decimal(factor_set.lean_threshold)
    return Result(
        outcome=outcome_for(employee, contractor, threshold, complete=not missing),
        employee_points=employee,
        contractor_points=contractor,
        threshold=threshold,
        answered=answered,
        total=total,
        rationale=rationale,
        missing_factors=missing,
    )


def answers_of(assessment: ClassificationAssessment) -> dict[str, str]:
    from .classification import answers

    return {row.question.code: row.answer for row in answers(assessment)}


def rationale_json(result: Result) -> list[dict[str, Any]]:
    return [asdict(reason) for reason in result.rationale]


@transaction.atomic
def apply_suggestion(assessment: ClassificationAssessment) -> Result:
    """Compute the suggestion from the saved answers and store it on the draft assessment."""
    from .classification import locked_error

    if assessment.locked:
        raise locked_error()
    result = suggest(assessment.factor_set, answers_of(assessment))
    assessment.suggestion = result.outcome
    assessment.employee_points = result.employee_points
    assessment.contractor_points = result.contractor_points
    assessment.rationale = rationale_json(result)
    assessment.suggested_at = timezone.now()
    assessment.save(
        update_fields=[
            "suggestion",
            "employee_points",
            "contractor_points",
            "rationale",
            "suggested_at",
            "updated_at",
        ]
    )
    return result
