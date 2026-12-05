"""N-11-T02 — ClassificationFactorSet + Factor + FactorQuestion (versioned; seed the CRA six
factors).

Acceptance: version 1 is seeded. Also: the six factors in order with 19 Yes / No / Not sure
questions, every pointing answer has a weight and a "why" sentence, both sides are reachable in
every factor, unconfirmed by the client with its source and a Québec note; ``current_set`` by day
and version; a published set is frozen (no edit, add or delete of factors / questions); a new
version is built as a draft and published (empty set / factor without a question refused); answer
indicators; validation codes and database checks; the seed is idempotent; platform data.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.people.classification_models import (
    Answer,
    ClassificationFactorSet,
    Factor,
    FactorQuestion,
    FactorSetStatus,
    Indicates,
    current_set,
)
from numo9.people.classification_seed import seed_factor_sets
from numo9.tenancy.checks import PLATFORM_MODELS

pytestmark = pytest.mark.django_db
D = dt.date
SIX = ["intention", "control", "tools", "financial_risk", "profit", "integration"]


def v1() -> ClassificationFactorSet:
    return ClassificationFactorSet.objects.get(code="cra", version=1)


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {field: [str(e.code) for e in errs] for field, errs in error.error_dict.items()}


def test_version_1_is_seeded_with_the_six_cra_factors() -> None:
    cra = v1()
    assert cra.status == FactorSetStatus.PUBLISHED and cra.published_at is not None
    assert cra.client_confirmed is False and "RC4110" in cra.source
    assert "client to confirm" in cra.note and "2085" in cra.quebec_note
    assert cra.effective_from == D(2026, 1, 1) and cra.lean_threshold == Decimal("0.650")
    assert [f.code for f in cra.factors.all()] == SIX
    assert [f.title for f in cra.factors.all()][:2] == ["Intention", "Control"]
    counts = {f.code: f.questions.count() for f in cra.factors.all()}
    assert counts == {
        "intention": 3,
        "control": 4,
        "tools": 3,
        "financial_risk": 3,
        "profit": 3,
        "integration": 3,
    }
    assert cra.questions().count() == 19
    assert cra.questions().first().code == "intention_agreement"  # type: ignore[union-attr]
    assert all(f.guidance for f in cra.factors.all())
    assert "Civil Code" in cra.factors.get(code="control").quebec_note


def test_every_pointing_answer_has_a_weight_and_a_reason_and_both_sides_exist() -> None:
    cra = v1()
    for question in cra.questions():
        question.full_clean()  # the seed passes the model's own rules
        for answer in (Answer.YES, Answer.NO):
            side, points, why = question.indicator(answer)
            if side != Indicates.NEITHER:
                assert points >= 1 and why
        assert question.indicator(Answer.NOT_SURE) == (Indicates.NEITHER, 0, "")
    for factor in cra.factors.all():
        sides = {q.indicator(a)[0] for q in factor.questions.all() for a in (Answer.YES, Answer.NO)}
        assert {Indicates.EMPLOYEE, Indicates.CONTRACTOR} <= sides, factor.code


def test_indicator_multiplies_by_the_question_weight() -> None:
    question = v1().questions().get(code="control_how")
    assert question.indicator("yes") == (
        "employee",
        3,
        "Your organisation decides how, when and where the work is done.",
    )
    assert question.indicator("no")[:2] == ("contractor", 3)
    neither = v1().questions().get(code="tools_significant")
    assert neither.indicator("no") == ("neither", 0, "")


def test_current_set_by_day_and_version() -> None:
    assert current_set("cra", D(2026, 6, 1)) == v1()
    assert current_set("cra", D(2025, 12, 31)) is None
    assert current_set("other", D(2026, 6, 1)) is None


def test_a_published_set_is_frozen() -> None:
    factor = v1().factors.get(code="control")
    question = factor.questions.get(code="control_how")
    factor.title = "Supervision"
    with pytest.raises(ValidationError) as error:
        factor.save()
    assert codes(error.value) == {"factor_set": ["people.classification.set_frozen"]}
    question.yes_weight = 5
    with pytest.raises(ValidationError):
        question.save()
    with pytest.raises(ValidationError):
        question.delete()
    with pytest.raises(ValidationError):
        FactorQuestion.objects.create(
            factor=factor,
            code="extra",
            position=9,
            text="Extra?",
            yes_indicates="employee",
            yes_rationale="x",
            no_indicates="neither",
        )
    with pytest.raises(ValidationError) as again:
        v1().publish()
    assert codes(again.value) == {"status": ["people.classification.set_frozen"]}
    assert factor.questions.count() == 4


def test_a_new_version_is_a_draft_then_published() -> None:
    v2 = ClassificationFactorSet.objects.create(
        code="cra", version=2, name="CRA factors v2", effective_from=D(2027, 1, 1), source="RC4110"
    )
    with pytest.raises(ValidationError) as empty:
        v2.publish()
    assert codes(empty.value) == {"factors": ["people.classification.set_empty"]}
    control = Factor.objects.create(
        factor_set=v2, code="control", position=1, title="Control", guidance="Who decides?"
    )
    with pytest.raises(ValidationError) as no_question:
        v2.publish()
    assert codes(no_question.value) == {"factors": ["people.classification.factor_empty"]}
    FactorQuestion.objects.create(
        factor=control,
        code="control_how",
        position=1,
        text="Who decides how the work is done?",
        yes_indicates="employee",
        yes_weight=3,
        yes_rationale="The payer decides.",
        no_indicates="contractor",
        no_weight=3,
        no_rationale="The worker decides.",
    )
    v2.publish()
    assert v2.frozen and current_set("cra", D(2027, 2, 1)) == v2
    assert current_set("cra", D(2026, 12, 31)) == v1()  # v1 still applies before
    assert v1().questions().count() == 19  # untouched


def test_validation_codes() -> None:
    draft = ClassificationFactorSet.objects.create(
        code="test", version=1, name="Test", effective_from=D(2026, 1, 1), source="x"
    )
    factor = Factor.objects.create(factor_set=draft, code="a", position=1, title="A", guidance="g")
    bad = FactorQuestion(
        factor=factor,
        code="q",
        position=1,
        text="Q?",
        weight=6,
        yes_indicates="employee",
        yes_weight=0,
        yes_rationale="",
        no_indicates="contractor",
        no_weight=9,
        no_rationale="ok",
    )
    with pytest.raises(ValidationError) as error:
        bad.full_clean()
    found = codes(error.value)
    assert found["weight"] == ["people.classification.weight"]
    assert found["yes_rationale"] == ["people.classification.rationale"]
    assert "people.classification.weight" in found["yes_weight"]
    assert "people.classification.weight" in found["no_weight"]
    draft.lean_threshold = Decimal("0.500")
    with pytest.raises(ValidationError) as threshold:
        draft.full_clean()
    assert codes(threshold.value)["lean_threshold"] == ["people.classification.threshold"]


def test_database_checks() -> None:
    draft = ClassificationFactorSet.objects.create(
        code="db", version=1, name="DB", effective_from=D(2026, 1, 1), source="x"
    )
    factor = Factor.objects.create(factor_set=draft, code="a", position=1, title="A", guidance="g")
    with transaction.atomic(), pytest.raises(IntegrityError):
        FactorQuestion.objects.create(
            factor=factor,
            code="q",
            position=1,
            text="Q?",
            weight=0,
            yes_indicates="employee",
            no_indicates="neither",
        )
    with transaction.atomic(), pytest.raises(IntegrityError):
        ClassificationFactorSet.objects.create(
            code="db", version=1, name="dup", effective_from=D(2026, 1, 1), source="x"
        )
    with transaction.atomic(), pytest.raises(IntegrityError):
        ClassificationFactorSet.objects.create(
            code="db",
            version=2,
            name="t",
            effective_from=D(2026, 1, 1),
            source="x",
            lean_threshold=Decimal("0.400"),
        )


def test_seed_is_idempotent_and_platform_data() -> None:
    assert seed_factor_sets() == 0
    assert ClassificationFactorSet.objects.filter(code="cra").count() == 1
    assert {
        "people.ClassificationFactorSet",
        "people.Factor",
        "people.FactorQuestion",
    } <= PLATFORM_MODELS
