"""N-03-T06 — ``WorkerPayItem``: a worker's earnings, deductions and benefits with amount / rate,
start / end dates and frequency.

Acceptance (unit): effective-dated. Also: row-level security, status current / scheduled /
ended, in force for a period, values the type's calculation needs, no overlap of the same type
(one-off items excepted), type and worker of the organisation, inactive type, DB checks, audit,
PROTECT and run items linked to their source.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError

from numo9.audit.models import AuditEvent
from numo9.payroll.models import PayItemFrequency, PayItemKind, PayRunItem, WorkerPayItem
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_item_helpers import assign, system_types
from tests.payroll_run_helpers import line, run, schedule
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def rules(error: ValidationError) -> dict[str, list[str]]:
    return {f: [e.code or "" for e in errs] for f, errs in error.error_dict.items()}


def test_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'payroll_workerpayitem'"
        )
        assert cursor.fetchone() == (True, True)


def test_effective_dated_status_and_in_force(org: Organisation) -> None:
    maya = worker(org)
    old = assign(org, maya, "union_dues", amount="20.00", effective_to=dt.date(2026, 6, 30))
    new = assign(org, maya, "union_dues", amount="22.50", effective_from=dt.date(2026, 7, 1))
    day = dt.date(2026, 7, 15)
    assert (old.status_on(day), new.status_on(day)) == ("ended", "current")
    assert new.status_on(dt.date(2026, 6, 1)) == "scheduled"
    assert old.in_force(dt.date(2026, 6, 28), dt.date(2026, 7, 11))
    assert new.in_force(dt.date(2026, 6, 28), dt.date(2026, 7, 11))
    assert not old.in_force(dt.date(2026, 7, 1))
    assert str(new) == "Maya Chen · Union dues"


def test_no_overlap_of_the_same_type_except_one_off(org: Organisation) -> None:
    maya = worker(org)
    assign(org, maya, "union_dues", amount="20.00")
    with pytest.raises(ValidationError) as caught:
        assign(org, maya, "union_dues", amount="22.50", effective_from=dt.date(2026, 7, 1))
    assert rules(caught.value) == {"effective_from": ["payroll.pay_item.overlap"]}
    assign(org, maya, "rrsp", amount="100.00")  # another type
    assign(org, maya, "bonus", amount="500.00", frequency=PayItemFrequency.ONCE)
    assign(org, maya, "bonus", amount="250.00", frequency=PayItemFrequency.ONCE)


def test_values_the_calculation_needs(org: Organisation) -> None:
    maya = worker(org)
    cases: dict[str, tuple[dict[str, str], dict[str, list[str]]]] = {
        "union_dues": ({}, {"amount": ["payroll.pay_item.amount"]}),
        "overtime": ({}, {"quantity": ["payroll.pay_item.quantity"]}),
        "vacation_pay": ({}, {"rate": ["payroll.pay_item.rate"]}),
    }
    for code, (fields, expected) in cases.items():
        with pytest.raises(ValidationError) as caught:
            assign(org, maya, code, **fields)
        assert rules(caught.value) == expected, code
    with pytest.raises(ValidationError) as caught:
        assign(org, maya, "vacation_pay", rate="104")
    assert rules(caught.value) == {"rate": ["payroll.pay_item.rate_range"]}
    with pytest.raises(ValidationError) as caught:
        assign(org, maya, "rrsp", amount="-5")
    assert rules(caught.value) == {"amount": ["payroll.pay_item.negative"]}
    with pytest.raises(ValidationError) as caught:
        assign(
            org,
            maya,
            "rrsp",
            amount="5",
            effective_from=dt.date(2026, 3, 1),
            effective_to=dt.date(2026, 2, 1),
        )
    assert "payroll.pay_item.dates" in rules(caught.value)["effective_to"]
    # Formula items take inputs (the calculator) and may carry the worked-out amount.
    car = assign(org, maya, "automobile", inputs={"cost": "36000.00", "days": 365})
    assert car.inputs["days"] == 365 and car.amount is None


def test_type_and_worker_of_the_organisation_and_inactive_type(org: Organisation) -> None:
    other = Organisation.objects.create(name="Other Co.")
    foreign = system_types(other)["union_dues"]
    maya = worker(org)
    with org_context(org):
        row = WorkerPayItem(
            organisation=org,
            worker=maya,
            item_type=foreign,
            amount=Decimal("1"),
            effective_from=dt.date(2026, 1, 1),
        )
        with pytest.raises(ValidationError) as caught:
            row.full_clean()
    assert rules(caught.value)["item_type"] == ["payroll.pay_item.item_type"]
    dues = system_types(org)["union_dues"]
    with org_context(org):
        dues.active = False
        dues.save()
    with pytest.raises(ValidationError) as caught:
        assign(org, maya, "union_dues", amount="20")
    assert rules(caught.value)["item_type"] == ["payroll.pay_item.inactive_type"]


@pytest.mark.parametrize(
    "fields",
    [
        {"effective_to": dt.date(2025, 12, 31)},
        {"frequency": "weekly"},
        {"quantity": Decimal("-1")},
        {"rate": Decimal("-1")},
    ],
)
def test_database_checks(org: Organisation, fields: dict[str, object]) -> None:
    maya = worker(org)
    dues = system_types(org)["union_dues"]
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        WorkerPayItem(
            organisation=org,
            worker=maya,
            item_type=dues,
            amount=Decimal("1"),
            effective_from=dt.date(2026, 1, 1),
            **fields,
        ).save()


def test_audited_protected_and_linked_from_run_items(org: Organisation) -> None:
    maya = worker(org)
    dues = assign(org, maya, "union_dues", amount="20.00")
    with org_context(org):
        dues.amount = Decimal("22.00")
        dues.save()
        events = list(
            AuditEvent.objects.filter(object_id=str(dues.public_id))
            .order_by("id")
            .values_list("action", "changes")
        )
    assert [a for a, _ in events] == [
        "payroll.workerpayitem.created",
        "payroll.workerpayitem.updated",
    ]
    assert events[1][1]["amount"] == ["20.00", "22.00"]
    pay_run = run(org, schedule(org))
    row = line(pay_run, maya, [(PayItemKind.DEDUCTION, "union_dues", "22.00")])
    with org_context(org):
        item = PayRunItem.objects.get(line=row)
        item.source, item.item_type = dues, dues.item_type
        item.save()
        assert list(dues.run_items.all()) == [item]
        with pytest.raises(ProtectedError):
            dues.delete()
        with pytest.raises(ProtectedError):
            maya.delete()
