"""M-02-T05 — ``WorkerAssignment``: effective-dated worker, position, manager, primary flag with a
no-overlap constraint.

Acceptance: an overlapping primary assignment is rejected. Also: the assign service closes the
current primary the day before a change (same day replaces it), refuses a back-dated change,
secondary assignments may overlap, primary_on resolves by date, own manager refused (model and
database), archived position refused, the database exclusion holds even when the model is
bypassed, RLS forced, audit.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.people.assignments import assign, history, primary_on
from numo9.people.models import WorkerAssignment
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.people_helpers import department, position, worker

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def setup(org: Organisation) -> dict[str, Any]:
    whs = department(org, "WHS", "Warehouse")
    return {
        "maya": worker(org),
        "dana": worker(org, legal_first_name="Dana", legal_last_name="Owen"),
        "lead": position(org, "Warehouse lead", whs),
        "ops": position(org, "Operations manager", department(org, "OPS", "Operations")),
        "project": position(org, "Project lead", whs),
    }


def code(error: ValidationError, field: str) -> str:
    return str(error.error_dict[field][0].code)


def test_overlapping_primary_rejected(org: Organisation, setup: dict[str, Any]) -> None:
    maya, lead, ops = setup["maya"], setup["lead"], setup["ops"]
    with org_context(org):
        WorkerAssignment.objects.create(
            organisation=org, worker=maya, position=lead, effective_from=D(2026, 1, 5)
        )
        clash = WorkerAssignment(
            organisation=org, worker=maya, position=ops, effective_from=D(2026, 6, 1)
        )
        with pytest.raises(ValidationError) as caught:
            clash.full_clean()
        assert code(caught.value, "effective_from") == "people.assignment.overlap"
        with pytest.raises(IntegrityError), transaction.atomic():
            clash.save()  # the database exclusion holds without the model check
    assert rls_flags("people_workerassignment") == (True, True)


def test_assign_service_and_resolver(org: Organisation, setup: dict[str, Any]) -> None:
    maya, dana = setup["maya"], setup["dana"]
    with org_context(org):
        first = assign(maya, setup["lead"], dana, D(2024, 3, 4))
        second = assign(maya, setup["ops"], dana, D(2026, 7, 1))
        first.refresh_from_db()
        assert first.effective_to == D(2026, 6, 30) and second.effective_to is None
        assert primary_on(maya, D(2026, 6, 30)) == first
        assert primary_on(maya, D(2026, 7, 1)) == second
        assert primary_on(maya, D(2024, 3, 3)) is None
        side = assign(maya, setup["project"], None, D(2026, 7, 1), primary=False)
        assert {a.pk for a in history(maya)} == {first.pk, second.pk, side.pk}
        third = assign(maya, setup["lead"], None, D(2026, 7, 1))  # same day: replaces
        second.refresh_from_db()
        assert second.deleted_at is not None and primary_on(maya, D(2026, 8, 1)) == third
        with pytest.raises(ValidationError) as caught:
            assign(maya, setup["ops"], dana, D(2026, 1, 1))
        assert code(caught.value, "effective_from") == "people.assignment.backdated"
        assert AuditEvent.objects.filter(object_type="people.WorkerAssignment").exists()


def test_rules(org: Organisation, setup: dict[str, Any]) -> None:
    maya, lead = setup["maya"], setup["lead"]
    with org_context(org):
        with pytest.raises(ValidationError) as caught:
            assign(maya, lead, maya, D(2026, 1, 5))
        assert code(caught.value, "manager") == "people.assignment.self"
        with pytest.raises(IntegrityError), transaction.atomic():
            WorkerAssignment.objects.create(
                organisation=org,
                worker=maya,
                position=lead,
                manager=maya,
                effective_from=D(2026, 1, 5),
            )
        lead.soft_delete()
        with pytest.raises(ValidationError) as caught:
            assign(maya, lead, None, D(2026, 1, 5))
        assert code(caught.value, "position") == "people.assignment.position"
