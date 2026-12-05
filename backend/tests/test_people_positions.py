"""M-02-T04 — ``Position`` model: title, department, FTE, pay grade min / max.

Acceptance: CRUD works. Also: title unique per department (case ignored; another department or
an archived position may reuse it), FTE above 0, pay grade not negative and min ≤ max (model and
database), archived department refused, RLS forced, audit.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.people.models import Position
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.people_helpers import department, position

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [e.code or "" for e in errs] for f, errs in error.error_dict.items()}


def test_crud(org: Organisation) -> None:
    whs = department(org, "WHS", "Warehouse")
    lead = position(
        org, "Warehouse lead", whs, pay_grade_min=Decimal("52000"), pay_grade_max=Decimal("64000")
    )
    assert lead.fte == Decimal("1.00") and str(lead) == "Warehouse lead"
    with org_context(org):
        lead.fte = Decimal("2.5")
        lead.full_clean()
        lead.save()
        assert Position.objects.get(pk=lead.pk).fte == Decimal("2.50")
        assert list(whs.positions.values_list("title", flat=True)) == ["Warehouse lead"]
        lead.soft_delete()
        assert not Position.objects.filter(deleted_at__isnull=True).exists()
        actions = set(
            AuditEvent.objects.filter(object_id=str(lead.public_id)).values_list(
                "action", flat=True
            )
        )
    assert {"people.position.created", "people.position.updated", "people.position.deleted"} <= (
        actions
    )
    assert rls_flags("people_position") == (True, True)


def test_rules(org: Organisation) -> None:
    whs = department(org, "WHS", "Warehouse")
    sal = department(org, "SAL", "Sales")
    position(org, "Lead", whs)
    with pytest.raises(ValidationError) as caught:
        position(org, "lead", whs)
    assert codes(caught.value) == {"title": ["people.position.title_taken"]}
    assert position(org, "Lead", sal).pk
    with pytest.raises(ValidationError) as caught:
        position(
            org,
            " ",
            whs,
            fte=Decimal("0"),
            pay_grade_min=Decimal("-1"),
            pay_grade_max=Decimal("-2"),
        )
    found = codes(caught.value)
    assert found["title"] == ["people.position.title"]
    assert "people.position.fte" in found["fte"]
    assert "people.position.grade" in found["pay_grade_min"]
    with pytest.raises(ValidationError) as caught:
        position(org, "Picker", whs, pay_grade_min=Decimal("44000"), pay_grade_max=Decimal("38000"))
    assert codes(caught.value) == {"pay_grade_max": ["people.position.grade_order"]}
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Position.objects.create(
            organisation=org,
            title="Bad",
            department=whs,
            pay_grade_min=Decimal("2"),
            pay_grade_max=Decimal("1"),
        )
    with org_context(org):
        sal.soft_delete()
    with pytest.raises(ValidationError) as caught:
        position(org, "New", sal)
    assert "people.position.department" in codes(caught.value)["department"]
