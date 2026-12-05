"""M-04-T02 — ChecklistTemplate / ChecklistTask models + default onboarding and offboarding
templates.

Acceptance: the templates are seeded. Also: the two defaults with their tasks (owner role, due
offset — negative before the last day —, required), once per organisation (a deleted or edited
seeded template is never recreated), default per kind (an existing default is kept, a name clash
renamed), validation codes and database checks, organisation scoping, forced RLS, audit.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.people.checklist_models import ChecklistTask, ChecklistTemplate
from numo9.people.checklists import default_template, ensure_default_templates
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


def test_default_templates_are_seeded(org: Organisation) -> None:
    created = ensure_default_templates(org)
    assert [t.code for t in created] == ["standard_onboarding", "standard_offboarding"]
    with org_context(org):
        onboarding = ChecklistTemplate.objects.get(code="standard_onboarding")
        offboarding = ChecklistTemplate.objects.get(code="standard_offboarding")
        assert (onboarding.kind, onboarding.is_default, onboarding.name) == (
            "onboarding",
            True,
            "Standard onboarding",
        )
        assert offboarding.kind == "offboarding" and offboarding.is_default
        tasks = list(onboarding.live_tasks())
        assert len(tasks) == 10 and [t.position for t in tasks] == list(range(1, 11))
        assert [t.code for t in tasks if t.required] == [
            "offer_letter",
            "sin_address",
            "td1",
            "safety",
        ]
        td1 = next(t for t in tasks if t.code == "td1")
        assert (td1.owner_role, td1.due_offset_days) == ("payroll", 4)
        leaving = {t.code: t for t in offboarding.live_tasks()}
        assert len(leaving) == 9
        assert leaving["exit_interview"].due_offset_days == -3
        assert {c for c, t in leaving.items() if t.required} == {
            "separation_letter",
            "access",
            "roe",
            "final_pay",
            "vacation_payout",
        }
        assert leaving["access"].owner_role == "it"
        assert default_template(org, "onboarding") == onboarding
        assert default_template(org, "offboarding") == offboarding
        assert AuditEvent.objects.filter(action="people.checklisttemplate.created").count() == 2


def test_seeding_runs_once_and_respects_the_organisations_choices(org: Organisation) -> None:
    ensure_default_templates(org)
    assert ensure_default_templates(org) == []
    with org_context(org):
        onboarding = ChecklistTemplate.objects.get(code="standard_onboarding")
        onboarding.name = "Warehouse onboarding"
        onboarding.save()
        ChecklistTemplate.objects.get(code="standard_offboarding").soft_delete()
    assert ensure_default_templates(org) == []  # archived copy not recreated
    with org_context(org):
        assert ChecklistTemplate.objects.filter(deleted_at__isnull=True).count() == 1
    assert default_template(org, "offboarding") is None


def test_existing_default_and_name_clash(org: Organisation) -> None:
    with org_context(org):
        own = ChecklistTemplate(
            organisation=org, kind="onboarding", name="Standard onboarding", is_default=True
        )
        own.full_clean()
        own.save()
    ensure_default_templates(org)
    with org_context(org):
        seeded = ChecklistTemplate.objects.get(code="standard_onboarding")
        assert seeded.name == "Standard onboarding (Numo9)" and seeded.is_default is False
        assert default_template(org, "onboarding") == own


def test_validation_codes(org: Organisation) -> None:
    ensure_default_templates(org)
    with org_context(org):
        template = ChecklistTemplate.objects.get(code="standard_onboarding")
        dup = ChecklistTemplate(
            organisation=org, kind="onboarding", name=" standard  ONBOARDING ", is_default=True
        )
        with pytest.raises(ValidationError) as error:
            dup.full_clean()
        assert codes(error.value) == {
            "name": ["people.checklist.name_taken"],
            "is_default": ["people.checklist.default_taken"],
        }
        with pytest.raises(ValidationError) as blank:
            ChecklistTemplate(organisation=org, kind="onboarding", name="  ").full_clean()
        assert "people.checklist.name" in codes(blank.value)["name"]
        task = ChecklistTask(
            organisation=org,
            template=template,
            code="td1",
            title="  ",
            owner_role="hr",
            due_offset_days=400,
        )
        with pytest.raises(ValidationError) as bad:
            task.full_clean()
        found = codes(bad.value)
        assert found["title"] == ["people.checklist.title"]
        assert found["due_offset_days"] == ["people.checklist.offset"]
        assert found["code"] == ["people.checklist.code_taken"]
        other = Organisation.objects.create(name="Other Co.")
        foreign = ChecklistTask(
            organisation=other, template=template, code="x", title="X", owner_role="hr"
        )
        with pytest.raises(ValidationError) as wrong:
            foreign.full_clean()
        assert codes(wrong.value)["template"] == ["people.checklist.template"]


def test_database_checks_scoping_and_rls(org: Organisation) -> None:
    ensure_default_templates(org)
    with org_context(org):
        template = ChecklistTemplate.objects.get(code="standard_onboarding")
        with transaction.atomic(), pytest.raises(IntegrityError):
            ChecklistTemplate.objects.create(
                organisation=org, kind="onboarding", name="Second", is_default=True
            )
        with transaction.atomic(), pytest.raises(IntegrityError):
            ChecklistTask.objects.create(
                organisation=org,
                template=template,
                code="far",
                title="Far",
                owner_role="hr",
                due_offset_days=-91,
            )
        with transaction.atomic(), pytest.raises(IntegrityError):
            ChecklistTask.objects.create(
                organisation=org, template=template, code="who", title="Who", owner_role="ceo"
            )
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert not ChecklistTemplate.objects.exists()
    for table in ("people_checklisttemplate", "people_checklisttask"):
        assert rls_flags(table) == (True, True)
