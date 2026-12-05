"""M-02-T03 — cycle prevention for the department tree.

Acceptance: moving a parent under its child is rejected. Also: self as parent, grandchild,
moving to top level, parent from another organisation or archived, the move service returns the
old parent (undo); property test: any sequence of random moves on a random tree is accepted
exactly when the new parent isn't the department or one of its descendants, and the tree never
contains a loop.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.people.models import Department
from numo9.people.structure import ancestors, descendants, move
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import department

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def code(error: ValidationError) -> str:
    return str(error.error_dict["parent"][0].code)


def test_parent_under_child_rejected(org: Organisation) -> None:
    ops = department(org, "OPS", "Operations")
    whs = department(org, "WHS", "Warehouse", parent=ops)
    north = department(org, "WHS-N", "Warehouse North", parent=whs)
    with org_context(org):
        with pytest.raises(ValidationError) as caught:
            move(whs, north)
        assert code(caught.value) == "people.department.loop"
        assert "Warehouse can't move under Warehouse North" in caught.value.messages[0]
        with pytest.raises(ValidationError):
            move(ops, north)  # grandchild
        with pytest.raises(ValidationError):
            move(ops, ops)
        whs.refresh_from_db()
        assert whs.parent_id == ops.pk
        assert move(north, ops) == whs  # old parent returned for undo
        assert move(north, None) == ops
        north.refresh_from_db()
        assert north.parent is None
        assert [d.code for d in descendants(ops)] == ["WHS"]


def test_parent_must_be_live_and_same_organisation(org: Organisation) -> None:
    ops = department(org, "OPS")
    theirs = department(Organisation.objects.create(name="Northern Lights Ltd."), "X")
    old = department(org, "OLD")
    with org_context(org):
        old.soft_delete()
        with pytest.raises(ValidationError) as caught:
            move(ops, theirs)
        assert code(caught.value) == "people.department.parent"
        with pytest.raises(ValidationError):
            move(ops, old)


@pytest.fixture
def forest(org: Organisation) -> list[Department]:
    rows: list[Department] = []
    for n in range(12):
        parent = rows[(n * 5) % len(rows)] if rows and n % 3 else None  # a fixed mixed tree
        rows.append(department(org, f"D{n}", f"Dept {n}", parent=parent))
    return rows


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(moves=st.lists(st.tuples(st.integers(0, 11), st.integers(-1, 11)), max_size=15))
def test_property_moves_never_make_a_loop(
    org: Organisation, forest: list[Department], moves: list[tuple[int, int]]
) -> None:
    with org_context(org), transaction.atomic():
        sid = transaction.savepoint()
        for who, to in moves:
            row = Department.objects.get(pk=forest[who].pk)
            target = Department.objects.get(pk=forest[to].pk) if to >= 0 else None
            below = {d.pk for d in descendants(row)} | {row.pk}
            should_fail = target is not None and target.pk in below
            try:
                move(row, target)
                assert not should_fail
            except ValidationError:
                assert should_fail
        for row in Department.objects.filter(pk__in=[d.pk for d in forest]):
            chain = [a.pk for a in ancestors(row)]
            assert row.pk not in chain and len(chain) == len(set(chain))
        transaction.savepoint_rollback(sid)
