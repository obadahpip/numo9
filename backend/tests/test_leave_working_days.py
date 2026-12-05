"""M-03-T08 — working-day calculator excluding weekends and the province's statutory holidays
(N-13 calendar).

Acceptance: a 5-day request spanning Victoria Day counts 4. Also: the observed day of a weekend
holiday, province-specific holidays (Family Day in Ontario, Fête nationale in Quebec), a request
across a province move, the federal calendar for a policy under the Canada Labour Code, the
organisation's own added / hidden days, half days next to a holiday, the balance preview and a
year without a calendar (refused, never read as "no holidays").
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.holidays.models import OrgHolidayAction, OrgStatHoliday
from numo9.leave import requests, working_days
from numo9.leave.models import LeaveError
from numo9.people.provinces import change_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import employee, policy

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def worker(org: Organisation) -> Any:
    return employee(org, hire_date=d(2020, 1, 6))


def code(error: LeaveError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def org_day(org: Organisation, **fields: Any) -> None:
    with org_context(org):
        OrgStatHoliday(organisation=org, reason="Employment contract", **fields).save()


def test_five_day_request_spanning_victoria_day_counts_4(org: Organisation, worker: Any) -> None:
    span = working_days.count(worker, d(2026, 5, 18), d(2026, 5, 22))
    assert span.days == D("4")
    assert span.holidays == (d(2026, 5, 18),)
    assert span.dates == tuple(d(2026, 5, day) for day in (19, 20, 21, 22))
    with org_context(org):
        r = requests.create(worker, policy(org), d(2026, 5, 18), d(2026, 5, 22))
    assert (r.days, r.hours_total) == (D("4"), D("30.00"))


def test_weekend_holiday_counts_on_its_observed_day(worker: Any) -> None:
    # Boxing Day Sat 26 Dec 2026 → observed Mon 28 Dec in Ontario
    span = working_days.count(worker, d(2026, 12, 28), d(2026, 12, 31))
    assert span.days == D("3") and span.holidays == (d(2026, 12, 28),)


def test_province_specific_holidays(org: Organisation) -> None:
    on = employee(org)
    qc = employee(
        org,
        legal_first_name="Luc",
        email="luc.tremblay@mapleandpine.ca",
        province_of_employment="QC",
        city="Montréal",
        province="QC",
        postal_code="H2X 1Y4",
    )
    family_week = (d(2026, 2, 16), d(2026, 2, 20))  # Family Day (ON), not a QC holiday
    fete_week = (d(2026, 6, 22), d(2026, 6, 26))  # Fête nationale Wed 24 June (QC only)
    assert working_days.count(on, *family_week).days == D("4")
    assert working_days.count(qc, *family_week).days == D("5")
    assert working_days.count(on, *fete_week).days == D("5")
    assert working_days.count(qc, *fete_week).days == D("4")


def test_a_request_across_a_province_move_uses_each_calendar(
    org: Organisation, worker: Any
) -> None:
    with org_context(org):
        change_province(worker, "QC", d(2026, 6, 24), today=d(2026, 6, 1))
    segments = working_days.province_segments(worker, d(2026, 6, 15), d(2026, 7, 3))
    assert segments == [
        (d(2026, 6, 15), d(2026, 6, 23), "ON"),
        (d(2026, 6, 24), d(2026, 7, 3), "QC"),
    ]
    # 15 weekdays − Fête nationale (QC, 24 June) − Canada Day (both) = 13
    assert working_days.count(worker, d(2026, 6, 15), d(2026, 7, 3)).days == D("13")
    # before the hire date's row: the first province
    assert working_days.province_segments(worker, d(2019, 12, 30), d(2019, 12, 31)) == [
        (d(2019, 12, 30), d(2019, 12, 31), "ON")
    ]


def test_federal_calendar_for_a_canada_labour_code_policy(org: Organisation, worker: Any) -> None:
    week = (d(2026, 11, 9), d(2026, 11, 13))  # Remembrance Day Wed 11 Nov: federal, not ON
    assert working_days.count(worker, *week).days == D("5")
    assert working_days.count(worker, *week, jurisdiction="FED").days == D("4")
    federal = policy(org, name="Vacation (Canada Labour Code)", jurisdiction="FED")
    with org_context(org):
        assert requests.create(worker, federal, *week).days == D("4")
        assert requests.create(worker, policy(org, name="Vacation 2"), *week).days == D("5")


def test_organisation_added_and_hidden_days(org: Organisation, worker: Any) -> None:
    org_day(org, jurisdiction="ON", action=OrgHolidayAction.ADD, name="Civic Holiday",
            date=d(2026, 8, 3))  # fmt: skip
    org_day(org, jurisdiction="ON", action=OrgHolidayAction.HIDE, date=d(2026, 5, 18))
    assert working_days.count(worker, d(2026, 8, 3), d(2026, 8, 7)).days == D("4")
    assert working_days.count(worker, d(2026, 5, 18), d(2026, 5, 22)).days == D("5")
    other = Organisation.objects.create(name="Other Co.")
    assert working_days.count(employee(other), d(2026, 8, 3), d(2026, 8, 7)).days == D("5")


def test_half_days_next_to_a_holiday(worker: Any) -> None:
    # Fri 15 May afternoon → Tue 19 May morning: 0.5 + (Mon 18 is Victoria Day) + 0.5
    span = working_days.count(
        worker, d(2026, 5, 15), d(2026, 5, 19), starts_afternoon=True, ends_morning=True
    )
    assert span.days == D("1")
    # a single holiday is no working day: submit is refused
    assert working_days.count(worker, d(2026, 5, 18), d(2026, 5, 18)).days == 0


def test_the_preview_counts_holidays_out(org: Organisation, worker: Any) -> None:
    from numo9.leave import ledger
    from numo9.leave.models import EntryKind

    p = policy(org)
    with org_context(org):
        ledger.post(worker, p, EntryKind.ACCRUAL, effective_date=d(2026, 1, 31), days=D("4"))
        seen = requests.preview(worker, p, d(2026, 5, 18), d(2026, 5, 22))
    assert (seen.requested, seen.after, seen.verdict) == (D("4"), D("0"), "ok")


def test_a_year_without_a_calendar_is_refused(org: Organisation, worker: Any) -> None:
    with pytest.raises(LeaveError) as caught:
        working_days.count(worker, d(2030, 5, 20), d(2030, 5, 24))
    assert code(caught.value) == "holidays.calendar_missing"
    with org_context(org), pytest.raises(LeaveError):
        requests.create(worker, policy(org), d(2030, 5, 20), d(2030, 5, 24))
