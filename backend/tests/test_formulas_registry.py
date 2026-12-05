"""H-11-T04: formula validation on save (schema, unknown variables, dry run) and the approval
workflow (approver ≠ author, same-date supersession, audit); resolution organisation → practice
→ platform on a date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.formulas import services
from numo9.formulas.evaluator import FormulaError
from numo9.formulas.models import Formula, FormulaScope, FormulaStatus
from numo9.formulas.validation import FormulaInvalid, validate
from numo9.tenancy.models import Organisation, Practice, PracticeAssignment
from tests.auth_helpers import make_user

pytestmark = pytest.mark.django_db

KEY = "tests.registry"
DAY = dt.date(2026, 1, 1)
INPUTS = [
    {"name": "D", "label": "Annual demand", "unit": "units/year", "min": "0", "sample": "1200"},
    {"name": "S", "label": "Ordering cost", "unit": "CAD/order", "min": "0", "sample": "50"},
    {
        "name": "H",
        "label": "Holding cost",
        "unit": "CAD/unit/year",
        "min": "0",
        "exclusive_min": True,
        "sample": "2",
    },
]


def codes(error: FormulaInvalid) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


def draft(user: Any = None, **fields: Any) -> Formula:
    values: dict[str, Any] = {
        "key": KEY,
        "name": "Wilson EOQ",
        "expression": "sqrt(2*D*S/H)",
        "inputs": INPUTS,
        "output_unit": "units",
        "effective_from": DAY,
        "user": user,
    }
    values.update(fields)
    return services.create_draft(**values)


@pytest.fixture
def people() -> tuple[Any, Any]:
    return make_user("author@maple.ca"), make_user("approver@maple.ca")


def test_validation_returns_cleaned_schema_and_sample_result() -> None:
    checked = validate("sqrt(2*D*S/H)", [*INPUTS, {"name": "spare", "sample": 1}])
    assert checked.variables == frozenset({"D", "S", "H"})
    assert checked.unused == ("spare",)
    assert checked.sample_result.quantize(Decimal("0.01")) == Decimal("244.95")
    assert checked.inputs[2]["exclusive_min"] is True and checked.inputs[3]["label"] == "spare"


def test_unknown_variable_is_rejected_at_registration() -> None:
    with pytest.raises(FormulaInvalid) as refused:
        draft(expression="sqrt(2*D*S/H) * K + Q")
    assert codes(refused.value) == {"expression": ["formulas.unknown_variable"]}
    assert "K, Q" in refused.value.error_dict["expression"][0].message
    assert not Formula.objects.filter(key=KEY).exists()


@pytest.mark.parametrize(
    ("expression", "inputs", "expected"),
    [
        ("D.real", INPUTS, {"expression": ["formulas.node"]}),
        ("sqrt(2*D*S/H)", "D,S,H", {"inputs": ["formulas.inputs.list"]}),
        ("D", [{"name": "1D", "sample": 1}], {"inputs": ["formulas.inputs.name"]}),
        ("D", [{"name": "sqrt", "sample": 1}], {"inputs": ["formulas.inputs.name"]}),
        (
            "D",
            [{"name": "D", "sample": 1}, {"name": "D", "sample": 2}],
            {"inputs": ["formulas.inputs.duplicate"]},
        ),
        ("D", [{"name": "D"}], {"inputs": ["formulas.inputs.sample"]}),
        ("D", [{"name": "D", "sample": "x"}], {"inputs": ["formulas.inputs.number"]}),
        (
            "D",
            [{"name": "D", "sample": 1, "min": 5, "max": 2}],
            {"inputs": ["formulas.inputs.range"]},
        ),
        (
            "D",
            [{"name": "D", "sample": 0, "min": 0, "exclusive_min": True}],
            {"inputs": ["formulas.inputs.sample"]},
        ),
        ("D", [{"name": "D", "sample": 1, "colour": "red"}], {"inputs": ["formulas.inputs.shape"]}),
        (
            "D/S",
            [{"name": "D", "sample": 1}, {"name": "S", "sample": 0}],
            {"expression": ["formulas.dry_run"]},
        ),
        ("sqrt(D)", [{"name": "D", "sample": -4}], {"expression": ["formulas.dry_run"]}),
    ],
)
def test_validation_refusals(expression: str, inputs: Any, expected: dict[str, list[str]]) -> None:
    with pytest.raises(FormulaInvalid) as refused:
        validate(expression, inputs)
    assert codes(refused.value) == expected


def test_bad_key_is_refused() -> None:
    with pytest.raises(FormulaInvalid) as refused:
        draft(key="Inventory EOQ")
    assert codes(refused.value) == {"key": ["formulas.key"]}


def test_self_approval_is_refused_and_another_person_approves(people: tuple[Any, Any]) -> None:
    author, approver = people
    formula = draft(author)
    assert (formula.version, formula.status, formula.scope) == (1, "draft", "platform")
    with pytest.raises(services.FormulaRefused) as refused:
        services.approve(formula, author)
    assert refused.value.code == "formulas.self_approval"
    with pytest.raises(services.FormulaRefused) as refused:
        services.approve(formula, None)
    assert refused.value.code == "formulas.approver"
    formula.refresh_from_db()
    assert formula.status == FormulaStatus.DRAFT
    services.approve(formula, approver)
    formula.refresh_from_db()
    assert formula.status == FormulaStatus.APPROVED
    assert formula.approved_by == approver and formula.approved_at is not None
    with pytest.raises(services.FormulaRefused) as refused:
        services.update_draft(formula, author, expression="D")
    assert refused.value.code == "formulas.not_draft"
    actions = list(
        AuditEvent.platform_events.filter(object_type="formulas.Formula")
        .order_by("created_at")
        .values_list("action", "actor_user_id")
    )
    assert actions == [
        ("formulas.formula.created", author.pk),
        ("formulas.formula.approved", approver.pk),
    ]


def test_update_draft_validates_and_audits_the_diff(people: tuple[Any, Any]) -> None:
    author, _approver = people
    formula = draft(author)
    with pytest.raises(FormulaInvalid):
        services.update_draft(formula, author, expression="D*Z")
    services.update_draft(formula, author, expression="sqrt(2*D*S/H) + 1", name="EOQ + 1")
    formula.refresh_from_db()
    assert formula.expression == "sqrt(2*D*S/H) + 1"
    event = AuditEvent.platform_events.get(action="formulas.formula.updated")
    assert event.changes["expression"] == ["sqrt(2*D*S/H)", "sqrt(2*D*S/H) + 1"]
    assert set(event.changes) == {"expression", "name"}


def test_same_date_approval_retires_the_previous_version(people: tuple[Any, Any]) -> None:
    author, approver = people
    first = services.approve(draft(author), approver)
    second = services.new_version_from(first, author, expression="sqrt(2*D*S/H)*1")
    assert second.version == 2 and second.status == FormulaStatus.DRAFT
    services.approve(second, approver)
    first.refresh_from_db()
    assert first.status == FormulaStatus.RETIRED and first.retired_at is not None
    assert services.resolve(KEY, on=DAY) == second
    retired = AuditEvent.platform_events.get(action="formulas.formula.retired")
    assert retired.meta["superseded_by"] == 2
    # A later effective date co-exists: the newest date not after the calculation date applies.
    later = services.new_version_from(second, author, effective_from=dt.date(2027, 1, 1))
    services.approve(later, approver)
    second.refresh_from_db()
    assert second.status == FormulaStatus.APPROVED
    assert services.resolve(KEY, on=dt.date(2026, 6, 30)) == second
    assert services.resolve(KEY, on=dt.date(2027, 1, 1)) == later
    assert services.resolve(KEY, on=dt.date(2025, 12, 31)) is None
    services.retire(later, approver)
    assert services.resolve(KEY, on=dt.date(2027, 6, 1)) == second
    assert [f.version for f in services.history(second)] == [3, 2, 1]


def test_resolution_order_organisation_practice_platform(people: tuple[Any, Any]) -> None:
    author, approver = people
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    other = Organisation.objects.create(name="Other Co.")
    practice = Practice.objects.create(name="Profitex")
    PracticeAssignment.objects.create(practice=practice, organisation=org, active=True)
    platform = services.approve(draft(author), approver)
    assert services.resolve(KEY, organisation=org, on=DAY) == platform
    by_practice = services.approve(draft(author, practice=practice, expression="D"), approver)
    assert by_practice.scope == FormulaScope.PRACTICE and by_practice.version == 1
    assert services.resolve(KEY, organisation=org, on=DAY) == by_practice
    assert services.resolve(KEY, organisation=other, on=DAY) == platform
    own = draft(author, organisation=org, expression="S")
    assert services.resolve(KEY, organisation=org, on=DAY) == by_practice  # drafts never used
    services.approve(own, approver)
    assert services.resolve(KEY, organisation=org, on=DAY) == own
    result = services.evaluate_formula(KEY, {"D": 1, "S": 7, "H": 1}, organisation=org, on=DAY)
    assert result.value == 7 and result.version_ref["scope"] == "organisation"
    assert set(services.visible(other).filter(key=KEY)) == {platform}
    assert set(services.visible(org).filter(key=KEY)) == {platform, by_practice, own}
    event = AuditEvent.platform_events.filter(
        action="formulas.formula.approved", practice=practice
    ).get()
    assert event.organisation_id is None
    with pytest.raises(services.FormulaNotFound):
        services.require("tests.missing", organisation=org, on=DAY)


def test_evaluate_version_checks_declared_ranges(people: tuple[Any, Any]) -> None:
    author, approver = people
    formula = services.approve(draft(author), approver)
    with pytest.raises(FormulaError) as refused:
        services.evaluate_version(formula, {"D": 1200, "S": 50, "H": 0})
    assert refused.value.code == "formulas.input_range"
    with pytest.raises(FormulaError) as refused:
        services.evaluate_version(formula, {"D": -1, "S": 50, "H": 2})
    assert refused.value.code == "formulas.input_range"
    result = services.evaluate_version(formula, {"D": 1200, "S": 50, "H": 2, "extra": 9})
    assert result.inputs == {"D": "1200", "S": "50", "H": "2"}
