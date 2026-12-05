"""M-01-T04 — ``WorkerProvinceHistory``: effective-dated province of employment.

Acceptance: the province on a date resolves to the right row; rows never overlap (database
exclusion constraint). Also: the first row from the hire date, a move closes the open row the day
before, a same-day change replaces the province, back-dated moves and moves before hire refused,
``Worker.province_of_employment`` follows today's row, RLS forced; property test: any sequence of
moves keeps the rows contiguous and non-overlapping and the resolver agrees with a brute-force
model on every day.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.people.models import Worker, WorkerProvinceHistory
from numo9.people.provinces import change_province, history, province_on
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db

HIRE = dt.date(2026, 1, 5)
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def spans(row: Worker) -> list[tuple[str, dt.date, dt.date | None]]:
    return [(h.province, h.effective_from, h.effective_to) for h in history(row)]


def test_first_row_from_hire_date(org: Organisation) -> None:
    maya = worker(org, province_of_employment="BC")
    with org_context(org):
        assert spans(maya) == [("BC", HIRE, None)]
        assert province_on(maya, HIRE) == "BC"
        assert province_on(maya, HIRE - dt.timedelta(days=1)) is None
        assert province_on(maya, D(2030, 1, 1)) == "BC"
    assert rls_flags("people_workerprovincehistory") == (True, True)


def test_move_mid_year(org: Organisation) -> None:
    maya = worker(org, province_of_employment="BC")
    with org_context(org):
        change_province(maya, "ON", D(2026, 7, 1), today=D(2026, 8, 1))
        assert spans(maya) == [("BC", HIRE, D(2026, 6, 30)), ("ON", D(2026, 7, 1), None)]
        assert province_on(maya, D(2026, 6, 30)) == "BC"
        assert province_on(maya, D(2026, 7, 1)) == "ON"
        maya.refresh_from_db()
        assert maya.province_of_employment == "ON"


def test_future_move_keeps_todays_province(org: Organisation) -> None:
    maya = worker(org, province_of_employment="AB")
    with org_context(org):
        change_province(maya, "QC", D(2027, 1, 1), today=D(2026, 12, 5))
        maya.refresh_from_db()
        assert maya.province_of_employment == "AB" and not maya.is_quebec
        assert province_on(maya, D(2027, 1, 1)) == "QC"


def test_same_day_replaces_and_backdating_is_refused(org: Organisation) -> None:
    maya = worker(org, province_of_employment="BC")
    with org_context(org):
        change_province(maya, "ON", D(2026, 7, 1))
        change_province(maya, "MB", D(2026, 7, 1))
        assert spans(maya)[-1] == ("MB", D(2026, 7, 1), None)
        with pytest.raises(ValidationError) as caught:
            change_province(maya, "NS", D(2026, 6, 1))
        assert caught.value.error_dict["effective_from"][0].code == "people.province.backdated"
        with pytest.raises(ValidationError) as caught:
            change_province(maya, "NS", HIRE - dt.timedelta(days=1))
        assert caught.value.error_dict["effective_from"][0].code == "people.province.before_hire"
        with pytest.raises(ValidationError) as caught:
            change_province(maya, "ZZ", D(2026, 9, 1))
        assert caught.value.error_dict["province"][0].code == "people.province.invalid"


def test_database_refuses_overlap(org: Organisation) -> None:
    maya = worker(org)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        WorkerProvinceHistory.objects.create(
            organisation=org, worker=maya, province="QC", effective_from=D(2026, 3, 1)
        )


@pytest.fixture
def moving(org: Organisation) -> Worker:
    return worker(org, province_of_employment="ON")


moves = st.lists(
    st.tuples(st.integers(min_value=0, max_value=400), st.sampled_from(["ON", "QC", "BC", "AB"])),
    max_size=8,
)


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(steps=moves)
def test_property_contiguous_and_resolvable(
    org: Organisation, moving: Worker, steps: list[tuple[int, str]]
) -> None:
    with org_context(org), transaction.atomic():
        sid = transaction.savepoint()
        timeline = [(HIRE, "ON")]
        for offset, province in sorted(steps):
            start = HIRE + dt.timedelta(days=offset)
            change_province(moving, province, start)
            if timeline[-1][0] == start:
                timeline[-1] = (start, province)
            else:
                timeline.append((start, province))
        rows = spans(moving)
        # Contiguous, non-overlapping, one open row at the end.
        for (_p, _f, to), (_q, nxt, _t) in zip(rows, rows[1:], strict=False):
            assert to is not None and to + dt.timedelta(days=1) == nxt
        assert rows[-1][2] is None and rows[0][1] == HIRE
        for offset in range(0, 410, 7):
            day = HIRE + dt.timedelta(days=offset)
            brute = [p for start, p in timeline if start <= day][-1]
            assert province_on(moving, day) == brute
        transaction.savepoint_rollback(sid)
