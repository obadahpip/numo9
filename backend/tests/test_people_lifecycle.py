"""M-01-T06 — status state machine (draft / active / on_leave / terminated) with rehire creating a
new ``EmploymentPeriod``.

Acceptance: illegal transitions are rejected; a rehire preserves history. Also: activation opens
the first period from the hire date, leave keeps it open, termination closes it with the reason and
sets the termination date (not before the start), rehire must start after the last day, the SIN
is re-checked on rehire, a worker created already active (import) gets its period, the Status
menu's allowed targets, periods can't overlap (database), the dispatcher, RLS forced.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.people import lifecycle
from numo9.people.models import EmploymentPeriod, Worker, WorkerStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.people_helpers import SIN_A, worker

pytestmark = pytest.mark.django_db
D = dt.date
S = WorkerStatus


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def code(error: ValidationError, field: str = "status") -> str:
    return str(error.error_dict[field][0].code)


def spans(row: Worker) -> list[tuple[dt.date, dt.date | None, str]]:
    return [(p.start_date, p.end_date, p.termination_reason) for p in lifecycle.periods(row)]


def test_full_lifecycle_and_rehire_keeps_history(org: Organisation) -> None:
    maya = worker(org)
    with org_context(org):
        assert lifecycle.allowed(maya) == ["active"]
        lifecycle.activate(maya)
        assert maya.status == S.ACTIVE and spans(maya) == [(D(2026, 1, 5), None, "")]
        lifecycle.start_leave(maya)
        assert maya.status == S.ON_LEAVE and lifecycle.open_period(maya) is not None
        lifecycle.end_leave(maya)
        lifecycle.terminate(maya, D(2026, 6, 30), "Resigned")
        assert maya.status == S.TERMINATED and maya.termination_date == D(2026, 6, 30)
        assert lifecycle.allowed(maya) == ["active"]
        lifecycle.rehire(maya, D(2026, 9, 1))
        maya.refresh_from_db()
        assert maya.status == S.ACTIVE and maya.hire_date == D(2026, 9, 1)
        assert maya.termination_date is None
        assert spans(maya) == [
            (D(2026, 1, 5), D(2026, 6, 30), "Resigned"),
            (D(2026, 9, 1), None, ""),
        ]
        assert Worker.objects.count() == 1  # same worker: history and YTD stay together


@pytest.mark.parametrize(
    ("start", "action", "arguments"),
    [
        (S.DRAFT, "start_leave", {}),
        (S.DRAFT, "terminate", {"day": D(2026, 2, 1)}),
        (S.DRAFT, "end_leave", {}),
        (S.DRAFT, "rehire", {"day": D(2026, 2, 1)}),
        (S.ACTIVE, "activate", {}),
        (S.ACTIVE, "end_leave", {}),
        (S.ACTIVE, "rehire", {"day": D(2026, 2, 1)}),
        (S.ON_LEAVE, "start_leave", {}),
        (S.TERMINATED, "start_leave", {}),
        (S.TERMINATED, "terminate", {"day": D(2026, 8, 1)}),
    ],
)
def test_illegal_transitions_rejected(
    org: Organisation, start: str, action: str, arguments: dict[str, object]
) -> None:
    row = worker(org)
    with org_context(org):
        if start != S.DRAFT:
            lifecycle.activate(row)
        if start == S.ON_LEAVE:
            lifecycle.start_leave(row)
        if start == S.TERMINATED:
            lifecycle.terminate(row, D(2026, 6, 30))
        with pytest.raises(ValidationError) as caught:
            lifecycle.transition(row, action, **arguments)
        assert code(caught.value) == "people.status.transition"
        row.refresh_from_db()
        assert row.status == start


def test_dates_checked(org: Organisation) -> None:
    row = worker(org)
    with org_context(org):
        lifecycle.activate(row)
        with pytest.raises(ValidationError) as caught:
            lifecycle.terminate(row, D(2025, 12, 31))
        assert code(caught.value, "termination_date") == "people.worker.termination_before_hire"
        lifecycle.terminate(row, D(2026, 6, 30))
        with pytest.raises(ValidationError) as caught:
            lifecycle.rehire(row, D(2026, 6, 30))
        assert code(caught.value, "hire_date") == "people.status.rehire_overlap"
        with pytest.raises(ValidationError) as caught:
            lifecycle.transition(row, "explode")
        assert code(caught.value, "action") == "people.status.action"


def test_rehire_rechecks_the_sin(org: Organisation) -> None:
    first = worker(org, sin=SIN_A)
    with org_context(org):
        lifecycle.activate(first)
        lifecycle.terminate(first, D(2026, 3, 31))
    worker(org, legal_first_name="Julien", sin=SIN_A)  # allowed: the first one is terminated
    with org_context(org), pytest.raises(ValidationError) as caught:
        lifecycle.rehire(first, D(2026, 5, 1))
    assert code(caught.value, "sin") == "people.sin.duplicate"


def test_created_active_gets_its_period(org: Organisation) -> None:
    imported = worker(org, status=S.ACTIVE)
    old = worker(org, legal_first_name="Ewan", status=S.TERMINATED, termination_date=D(2026, 4, 30))
    with org_context(org):
        assert spans(imported) == [(D(2026, 1, 5), None, "")]
        assert spans(old) == [(D(2026, 1, 5), D(2026, 4, 30), "")]


def test_database_refuses_overlapping_periods(org: Organisation) -> None:
    row = worker(org, status=S.ACTIVE)
    assert rls_flags("people_employmentperiod") == (True, True)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        EmploymentPeriod.objects.create(
            organisation=org, worker=row, start_date=D(2025, 1, 1), end_date=D(2026, 2, 1)
        )
