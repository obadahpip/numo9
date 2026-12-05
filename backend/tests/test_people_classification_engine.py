"""N-11-T04 — suggestion engine: weighted indicators per question → employee-leaning /
contractor-leaning / inconclusive with a rationale list.

Acceptance: fixture answers → expected suggestion (tests/fixtures/classification/
cra_v1_scenarios.json, worked out by hand for CRA set version 1). Also: the threshold boundary
(exactly 65 % leans, below doesn't) and the question weight multiplier on a small draft set; the
"why" list in questionnaire order with counted answers, Not sure answers and missing factors;
shares; apply_suggestion stores the result on the draft and refuses a determined assessment; a
suggestion is never a determination (worker type unchanged).
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from numo9.people import classification
from numo9.people.classification_engine import (
    ANSWER,
    MISSING,
    NOT_SURE,
    apply_suggestion,
    outcome_for,
    suggest,
)
from numo9.people.classification_models import (
    AssessmentStatus,
    ClassificationFactorSet,
    Factor,
    FactorQuestion,
    Suggestion,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
FIXTURE = Path(__file__).parent / "fixtures" / "classification" / "cra_v1_scenarios.json"
SCENARIOS = json.loads(FIXTURE.read_text(encoding="utf-8"))["scenarios"]


def cra() -> ClassificationFactorSet:
    return ClassificationFactorSet.objects.get(code="cra", version=1)


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["name"] for s in SCENARIOS])
def test_fixture_answers_give_the_expected_suggestion(scenario: dict[str, Any]) -> None:
    result = suggest(cra(), scenario["answers"])
    expected = scenario["expected"]
    assert result.outcome == expected["outcome"]
    assert (result.employee_points, result.contractor_points) == (
        expected["employee_points"],
        expected["contractor_points"],
    )
    assert len(result.counted()) == expected["counted"]
    assert sum(1 for r in result.rationale if r.kind == NOT_SURE) == expected["not_sure"]
    assert result.missing_factors == expected["missing"]
    assert result.total == 19 and result.answered == len(scenario["answers"])
    assert all(r.reason and r.points > 0 for r in result.counted())


def test_ravi_rationale_reads_in_questionnaire_order() -> None:
    ravi = next(s for s in SCENARIOS if s["name"].startswith("Ravi"))
    result = suggest(cra(), ravi["answers"])
    first = result.rationale[0]
    assert (first.kind, first.factor, first.question, first.indicates, first.points) == (
        ANSWER,
        "intention",
        "intention_agreement",
        "contractor",
        1,
    )
    assert first.reason == "A written agreement says the worker is self-employed."
    unsure = [r.question for r in result.rationale if r.kind == NOT_SURE]
    assert unsure == ["intention_conduct", "profit_efficiency"]
    employee_side = [r for r in result.counted() if r.indicates == "employee"]
    assert [(r.factor, r.reason) for r in employee_side] == [
        ("integration", "The work is part of your organisation's regular activities.")
    ]
    assert result.share("contractor") == Decimal("0.935")
    assert result.share("employee") == Decimal("0.065")
    factors = [r.factor for r in result.rationale]
    assert factors == sorted(factors, key=[f.code for f in cra().factors.all()].index)


def test_missing_factor_is_listed() -> None:
    incomplete = next(s for s in SCENARIOS if s["name"].startswith("incomplete"))
    result = suggest(cra(), incomplete["answers"])
    assert [(r.kind, r.factor, r.factor_title) for r in result.rationale if r.kind == MISSING] == [
        (MISSING, "integration", "Integration")
    ]
    assert suggest(cra(), {}).outcome == Suggestion.INCONCLUSIVE
    assert len(suggest(cra(), {}).missing_factors) == 6
    assert suggest(cra(), {}).share("employee") is None


def small_set(threshold: str = "0.650") -> ClassificationFactorSet:
    """One factor: contractor questions worth 5, 5 (weight 1) and 3; employee worth 5 and 1 × 2."""
    draft = ClassificationFactorSet.objects.create(
        code="t",
        version=1,
        name="Boundary",
        effective_from=dt.date(2026, 1, 1),
        source="test",
        lean_threshold=Decimal(threshold),
    )
    factor = Factor.objects.create(factor_set=draft, code="a", position=1, title="A", guidance="g")
    for i, (side, points, weight) in enumerate(
        [
            ("contractor", 5, 1),
            ("contractor", 5, 1),
            ("contractor", 3, 1),
            ("employee", 5, 1),
            ("employee", 1, 2),
        ],
        1,
    ):
        FactorQuestion.objects.create(
            factor=factor,
            code=f"q{i}",
            position=i,
            text=f"Question {i}?",
            weight=weight,
            yes_indicates=side,
            yes_weight=points,
            yes_rationale=f"Reason {i}",
            no_indicates="neither",
            no_weight=0,
        )
    draft.publish()
    return draft


def test_threshold_boundary_and_question_weight() -> None:
    boundary = small_set()
    # 13 contractor : 7 employee (5 + 1 × 2) = 65 % exactly → leaning.
    at = suggest(boundary, {f"q{i}": "yes" for i in range(1, 6)})
    assert (at.contractor_points, at.employee_points) == (13, 7)
    assert at.outcome == Suggestion.CONTRACTOR_LEANING and at.share("contractor") == Decimal(
        "0.650"
    )
    # 10 : 7 → 58.8 % → inconclusive.
    below = suggest(boundary, {"q1": "yes", "q2": "yes", "q3": "no", "q4": "yes", "q5": "yes"})
    assert (below.contractor_points, below.employee_points, below.outcome) == (
        10,
        7,
        Suggestion.INCONCLUSIVE,
    )
    # 0 : 7 → employee-leaning; question 5 counts 1 × 2.
    employee = suggest(boundary, {"q1": "no", "q4": "yes", "q5": "yes"})
    assert employee.outcome == Suggestion.EMPLOYEE_LEANING
    assert [r.points for r in employee.counted()] == [5, 2]
    assert outcome_for(13, 7, Decimal("0.650"), complete=True) == Suggestion.EMPLOYEE_LEANING
    assert outcome_for(7, 13, Decimal("0.650"), complete=True) == Suggestion.CONTRACTOR_LEANING
    assert outcome_for(0, 0, Decimal("0.650"), complete=True) == Suggestion.INCONCLUSIVE
    assert outcome_for(7, 13, Decimal("0.650"), complete=False) == Suggestion.INCONCLUSIVE


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_apply_suggestion_stores_it_and_never_decides(org: Organisation) -> None:
    ravi_answers = next(s for s in SCENARIOS if s["name"].startswith("Ravi"))["answers"]
    ravi = worker(org, legal_first_name="Ravi", legal_last_name="Singh")
    with org_context(org):
        draft = classification.start_assessment(ravi)
        for code, value in ravi_answers.items():
            classification.answer(draft, code, value)
        result = apply_suggestion(draft)
        draft.refresh_from_db()
        assert draft.suggestion == Suggestion.CONTRACTOR_LEANING == result.outcome
        assert (draft.employee_points, draft.contractor_points) == (2, 29)
        assert draft.suggested_at is not None and len(draft.rationale) == 19
        assert draft.rationale[0]["kind"] == "answer" and draft.rationale[0]["points"] == 1
        # A suggestion is not a determination.
        assert draft.status == AssessmentStatus.DRAFT and draft.determination == ""
        ravi.refresh_from_db()
        assert ravi.type == "employee"
        draft.status = AssessmentStatus.DETERMINED
        draft.determination, draft.treatment, draft.reason = "contractor", "no_withholding", "x"
        draft.effective_from = dt.date(2026, 7, 1)
        draft.determined_at = timezone.now()
        draft.save()
        with pytest.raises(ValidationError) as locked:
            apply_suggestion(draft)
        assert locked.value.error_dict["assessment"][0].code == (
            "people.classification.assessment_locked"
        )
