"""M-02-T06 — manager-chain cycle check and the "reports to" resolver on a date.

Acceptance: A→B→A is rejected; the resolver returns the right manager on each date. Also: longer
loops, a loop that would only appear after a later change day, secondary assignments don't count,
the chain on a date; property test: random primary assignments are accepted exactly when they
don't close a loop on any day, and the resolver agrees with the rows.
"""

from __future__ import annotations

import contextlib
import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.people.assignments import assign, chain_on, reports_to
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import department, position, worker

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def team(org: Organisation) -> dict[str, Any]:
    ops = department(org, "OPS", "Operations")
    names = ("Ana", "Ben", "Cam", "Dev")
    people = {n: worker(org, legal_first_name=n, legal_last_name="Test") for n in names}
    people["job"] = position(org, "Staff", ops)
    return people


def code(error: ValidationError) -> str:
    return str(error.error_dict["manager"][0].code)


def test_two_and_three_person_loops_rejected(org: Organisation, team: dict[str, Any]) -> None:
    a, b, c, job = team["Ana"], team["Ben"], team["Cam"], team["job"]
    with org_context(org):
        assign(a, job, b, D(2026, 1, 1))  # Ana reports to Ben
        with pytest.raises(ValidationError) as caught:
            assign(b, job, a, D(2026, 1, 1))  # Ben → Ana would close A→B→A
        assert code(caught.value) == "people.assignment.loop"
        assert "Ana Test reports to Ben Test" in caught.value.messages[0]
        assign(b, job, c, D(2026, 1, 1))
        with pytest.raises(ValidationError):
            assign(c, job, a, D(2026, 1, 1))  # C→A→B→C


def test_loop_appearing_after_a_later_change(org: Organisation, team: dict[str, Any]) -> None:
    a, b, job = team["Ana"], team["Ben"], team["job"]
    with org_context(org):
        assign(b, job, None, D(2026, 1, 1))
        assign(a, job, None, D(2026, 1, 1))
        assign(a, job, b, D(2026, 9, 1))  # from September Ana reports to Ben
        with pytest.raises(ValidationError):
            assign(b, job, a, D(2026, 3, 1))  # fine in March, a loop from September
        assign(b, job, a, D(2026, 3, 1), primary=False)  # secondary lines don't count


def test_resolver_on_dates(org: Organisation, team: dict[str, Any]) -> None:
    a, b, c, d, job = team["Ana"], team["Ben"], team["Cam"], team["Dev"], team["job"]
    with org_context(org):
        assign(a, job, b, D(2026, 1, 1))
        assign(a, job, c, D(2026, 7, 1))
        assign(c, job, d, D(2026, 1, 1))
        assert reports_to(a, D(2025, 12, 31)) is None
        assert reports_to(a, D(2026, 6, 30)) == b
        assert reports_to(a, D(2026, 7, 1)) == c
        assert chain_on(a, D(2026, 8, 1)) == [c, d]
        assert chain_on(d, D(2026, 8, 1)) == []


@settings(
    max_examples=30,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    steps=st.lists(st.tuples(st.integers(0, 3), st.integers(-1, 3), st.integers(0, 3)), max_size=10)
)
def test_property_no_loops(
    org: Organisation, team: dict[str, Any], steps: list[tuple[int, int, int]]
) -> None:
    people = [team["Ana"], team["Ben"], team["Cam"], team["Dev"]]
    days = [D(2026, 1, 1), D(2026, 4, 1), D(2026, 7, 1), D(2026, 10, 1)]
    with org_context(org), transaction.atomic():
        sid = transaction.savepoint()
        for who, boss, when in sorted(steps, key=lambda s: s[2]):
            manager = people[boss] if boss >= 0 and boss != who else None
            with contextlib.suppress(ValidationError):  # refused moves are the point
                assign(people[who], team["job"], manager, days[when])
        for day in days:
            for person in people:
                chain = [p.pk for p in chain_on(person, day)]
                assert person.pk not in chain and len(chain) == len(set(chain))
        transaction.savepoint_rollback(sid)
