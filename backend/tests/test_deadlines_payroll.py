"""O-04-T05 — payroll remittance deadlines from the N-07 remitter type. Acceptance: an
accelerated threshold 2 remitter gets four deadlines a month (1–7, 8–14, 15–21, 22–end, each
three working days after); quarterly, regular and threshold 1 follow their own rules; computed
remittances (amount, the Revenu Québec row) win over the schedule and give the past."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from decimal import Decimal
from typing import Any

import pytest

from numo9.deadlines.generators import Context, payroll
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.remittance_helpers import profile

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
TODAY = day(2026, 6, 15)


def _plan(org: Organisation, today: dt.date = TODAY) -> list[Any]:
    with org_context(org):
        return payroll(Context.of(org, today))


def _in_month(rows: list[Any], year: int, month: int) -> list[tuple[str, str, str]]:
    return sorted(
        (r.period_start.isoformat(), r.period_end.isoformat(), r.due_date.isoformat())
        for r in rows
        if (r.period_start.year, r.period_start.month) == (year, month)
    )


def test_accelerated_threshold_2_yields_four_per_month() -> None:
    org = Organisation.objects.create(name="Fast Payroll Ltd.")
    profile(org, "accelerated_2")
    rows = _plan(org)
    assert _in_month(rows, 2026, 7) == [
        ("2026-07-01", "2026-07-07", "2026-07-10"),
        ("2026-07-08", "2026-07-14", "2026-07-17"),
        ("2026-07-15", "2026-07-21", "2026-07-24"),
        ("2026-07-22", "2026-07-31", "2026-08-05"),  # 3 working days after Fri 31 Jul
    ]
    per_month = Counter((r.period_start.year, r.period_start.month) for r in rows)
    # every whole month inside the 12-month horizon
    assert all(count == 4 for month, count in per_month.items() if (2026, 6) < month < (2027, 6))
    assert len([m for m in per_month if (2026, 6) < m < (2027, 6)]) == 11
    assert {r.type for r in rows} == {"payroll_remittance"}
    assert len({r.natural_key for r in rows}) == len(rows)


def test_other_remitter_types() -> None:
    quarterly = Organisation.objects.create(name="Small Employer Ltd.")
    profile(quarterly, "quarterly")
    rows = _plan(quarterly)
    assert [(r.period_start.isoformat(), r.due_date.isoformat()) for r in rows][:3] == [
        ("2026-04-01", "2026-07-15"),
        ("2026-07-01", "2026-10-15"),
        ("2026-10-01", "2027-01-15"),
    ]
    regular = Organisation.objects.create(name="Regular Ltd.")
    profile(regular, "regular")
    assert _in_month(_plan(regular), 2026, 10) == [("2026-10-01", "2026-10-31", "2026-11-16")]
    threshold_1 = Organisation.objects.create(name="Threshold One Ltd.")
    profile(threshold_1, "accelerated_1")
    assert _in_month(_plan(threshold_1), 2026, 7) == [
        ("2026-07-01", "2026-07-15", "2026-07-27"),  # 25 Jul is a Saturday
        ("2026-07-16", "2026-07-31", "2026-08-10"),
    ]


def test_type_change_from_a_date_switches_the_schedule() -> None:
    org = Organisation.objects.create(name="Changing Ltd.")
    profile(org, "regular", effective_to=day(2026, 12, 31))
    profile(org, "accelerated_2", effective_from=day(2027, 1, 1))
    rows = _plan(org)
    assert len(_in_month(rows, 2026, 12)) == 1
    assert len(_in_month(rows, 2027, 1)) == 4


def test_computed_remittances_win_and_give_the_past() -> None:
    from numo9.remittances.models import Remittance

    org = Organisation.objects.create(name="Computed Ltd.")
    prof = profile(org, "regular")
    with org_context(org):
        for agency, amount in (("cra", "4218.30"), ("rq", "1100.00")):
            Remittance.objects.create(
                organisation=org,
                profile=prof,
                registration=prof.registration,
                agency=agency,
                remitter_type="regular",
                period_start=day(2026, 5, 1),
                period_end=day(2026, 5, 31),
                nominal_due_date=day(2026, 6, 15),
                due_date=day(2026, 6, 15),
                amount=Decimal(amount),
            )
    rows = _plan(org, day(2026, 6, 1))
    may = [r for r in rows if r.period_start == day(2026, 5, 1)]
    assert sorted((r.natural_key.endswith(":rq"), r.amount) for r in may) == [
        (False, Decimal("4218.30")),
        (True, Decimal("1100.00")),
    ]
    assert not [r for r in rows if r.period_start == day(2026, 4, 1)]  # no remittance: no deadline
    from numo9.remittances.events import natural_key

    with org_context(org):
        keys = {natural_key(r) for r in Remittance.objects.all()}
    assert keys == {r.natural_key for r in may}  # the same key N-07 publishes
