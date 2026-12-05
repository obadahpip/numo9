"""M-02-T02 — ``Department`` model: parent FK, code, name, cost-centre link to a tracking option.

Acceptance: the migration applies; code unique per organisation. Also: case ignored, another
organisation and an archived department may reuse a code, code format, name required, the
tracking option defaults to the code (and keeps an explicit one), a department can't be its own
parent (database), tree navigation through children, RLS forced, changes audited.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.people.models import Department
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import ordinary_role, raw_count, rls_flags
from tests.people_helpers import department

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [e.code or "" for e in errs] for f, errs in error.error_dict.items()}


def test_unique_code_per_organisation(org: Organisation) -> None:
    ops = department(org, "OPS", "Operations")
    assert ops.tracking_option == "OPS" and str(ops) == "OPS · Operations"
    with pytest.raises(ValidationError) as caught:
        department(org, "ops", "Other")
    assert codes(caught.value) == {"code": ["people.department.code_taken"]}
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Department.objects.create(organisation=org, code="Ops", name="Dup")
    assert department(Organisation.objects.create(name="Northern Lights Ltd."), "OPS").pk
    with org_context(org):
        ops.soft_delete()
    assert department(org, "OPS", "Operations again").pk


def test_format_name_tracking_and_parent(org: Organisation) -> None:
    with pytest.raises(ValidationError) as caught:
        department(org, "-bad code!", " ")
    assert codes(caught.value) == {
        "code": ["people.department.code_format"],
        "name": ["people.department.name"],
    }
    ops = department(org, "OPS", "Operations")
    whs = department(org, "WHS", "Warehouse", parent=ops, tracking_option="CC-410")
    assert whs.tracking_option == "CC-410"
    with org_context(org):
        assert list(ops.children.all()) == [whs]
        ops.parent = ops
        with pytest.raises(IntegrityError), transaction.atomic():
            ops.save()


def test_rls_and_audit(org: Organisation) -> None:
    assert rls_flags("people_department") == (True, True)
    department(Organisation.objects.create(name="Northern Lights Ltd."), "THEIRS")
    ops = department(org, "OPS", "Operations")
    with org_context(org), ordinary_role():
        assert raw_count("people_department") == 1
    with org_context(org):
        ops.name = "Operations & Logistics"
        ops.save()
        actions = set(
            AuditEvent.objects.filter(object_id=str(ops.public_id)).values_list("action", flat=True)
        )
    assert {"people.department.created", "people.department.updated"} <= actions
