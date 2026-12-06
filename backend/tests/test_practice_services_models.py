"""O-01-T03 — ``ServiceCategory`` and ``Service`` models + migration.

Acceptance: the migration applies (and rolls back — checked with ``migrate practice 0001`` on the
development database, see the commit); the model enforces its rules — per-unit billing names a
unit, the tax code is a sales code, codes are unique among live services of a practice (a deleted
service frees its code), category names unique per practice, the deliverables checklist matches
its schema.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from numo9.practice.deliverables import validate_deliverables
from numo9.practice.models import BillingType, Service, ServiceCategory
from numo9.tenancy.context import practice_context
from tests.practice_helpers import service
from tests.workspace_helpers import practice

pytestmark = pytest.mark.django_db


def test_the_migration_is_applied() -> None:
    executor = MigrationExecutor(connection)
    applied = executor.loader.applied_migrations
    assert ("practice", "0002_service_catalogue") in applied
    assert not executor.migration_plan(executor.loader.graph.leaf_nodes())


def test_a_service_with_its_category_and_checklist() -> None:
    firm = practice("Lakeview CPA")
    with practice_context(firm):
        books = ServiceCategory.objects.create(name="Bookkeeping")
    row = service(
        firm,
        "  Monthly   bookkeeping ",
        code="svc-001",
        category=books,
        deliverables=[
            {"key": "reconcile", "label": " Code and  reconcile ", "kind": "task"},
            {"key": "statements", "label": "Statements", "kind": "document", "due_offset_days": 3},
        ],
    )
    assert (row.name, row.code, row.unit_label) == ("Monthly bookkeeping", "SVC-001", "")
    assert row.deliverables[0] == {
        "key": "reconcile",
        "label": "Code and reconcile",
        "kind": "task",
        "due_offset_days": None,
    }
    assert row.is_recurring and not row.is_archived and not row.portal_visible
    with practice_context(firm):  # related managers are practice-scoped too
        assert list(books.services.all()) == [row]


def _db_refuses(**fields: Any) -> None:
    firm = practice("Lakeview CPA")
    values = {"name": "X", "code": "X1", "default_tax_code": "sales.ON.standard", **fields}
    with transaction.atomic(), pytest.raises(IntegrityError):
        Service(practice=firm, **values).save()


def test_database_rules() -> None:
    _db_refuses(billing_type=BillingType.PER_UNIT, unit_label="")
    _db_refuses(billing_type=BillingType.MONTHLY, unit_label="slip")
    _db_refuses(default_tax_code="purchase.ON.standard")
    _db_refuses(billing_type="weekly")


def test_codes_are_unique_among_live_services_of_a_practice() -> None:
    firm, rival = practice("Lakeview CPA"), practice("Rival LLP")
    first = service(firm, code="SVC-1")
    service(rival, code="SVC-1")  # another practice: fine
    with transaction.atomic(), pytest.raises(IntegrityError):
        Service(
            practice=firm, name="Other", code="svc-1", default_tax_code="sales.ON.standard"
        ).save()
    first.soft_delete()
    service(firm, code="SVC-1")  # a deleted service frees its code


def test_category_names_are_unique_per_practice_ignoring_case() -> None:
    firm = practice("Lakeview CPA")
    with practice_context(firm):
        ServiceCategory.objects.create(name="Payroll")
        with transaction.atomic(), pytest.raises(IntegrityError):
            ServiceCategory.objects.create(name="payroll")


def test_model_validation_codes() -> None:
    firm = practice("Lakeview CPA")
    row = Service(practice=firm, name=" ", code="", billing_type=BillingType.PER_UNIT)
    row.default_tax_code = "sales.ON.standard"
    row.deliverables = [{"key": "Bad Key", "label": "x", "kind": "task"}]
    with pytest.raises(ValidationError) as refused:
        row.clean()
    codes = {field: errors[0].code for field, errors in refused.value.error_dict.items()}
    assert codes == {
        "name": "practice.service.name_required",
        "code": "practice.service.code_required",
        "unit_label": "practice.service.unit_required",
        "deliverables": "practice.service.deliverables",
    }


@pytest.mark.parametrize(
    "value",
    [
        "not a list",
        [{"key": "a", "label": "A", "kind": "meeting"}],
        [{"key": "a", "label": "", "kind": "task"}],
        [{"key": "a", "label": "A", "kind": "task"}, {"key": "a", "label": "B", "kind": "task"}],
        [{"key": "a", "label": "A", "kind": "task", "due_offset_days": 400}],
        [{"key": "a", "label": "A", "kind": "task", "due_offset_days": True}],
        [{"key": "a", "label": "A", "kind": "task", "extra": 1}],
        [{"key": str(n), "label": "A", "kind": "task"} for n in range(51)],
    ],
)
def test_deliverables_schema_refusals(value: Any) -> None:
    with pytest.raises(ValidationError) as refused:
        validate_deliverables(value)
    assert refused.value.code == "practice.service.deliverables"


def test_empty_checklist() -> None:
    assert validate_deliverables(None) == [] == validate_deliverables([])
