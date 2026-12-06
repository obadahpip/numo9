"""N-07-T04 — remitting periods and due dates per remitter type, with the business-day
adjustment (N-13 federal calendar).

Acceptance: accelerated threshold 1 fixtures correct (unit + property). Also: regular, quarterly
and threshold 2 fixtures (incl. Christmas / Boxing Day observed and New Year's Day), a year with
no federal calendar (weekends only, flagged), an organisation's own holiday never moves a CRA due
date, periods() in order, the remitter profile starts on a period start; property tests over
2026–2027 for the four types: the day is in its period, periods are contiguous, due dates are
business days after the period and the roll is short, threshold 2 is exactly 3 working days.
"""

from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.holidays.models import OrgStatHoliday
from numo9.holidays.seed import seed_calendars
from numo9.remittances.models import RemittanceError, RemitterType
from numo9.remittances.schedule import BusinessDays, is_period_start, period_containing, periods
from numo9.remittances.seed import seed_rules
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.remittance_helpers import profile

pytestmark = pytest.mark.django_db

D = dt.date
T1, T2 = RemitterType.ACCELERATED_1, RemitterType.ACCELERATED_2


@pytest.fixture(autouse=True)
def seeded() -> None:
    seed_rules()
    seed_calendars()


def summary(remitter_type: str, day: dt.date) -> tuple[dt.date, dt.date, dt.date, dt.date, bool]:
    p = period_containing(remitter_type, day)
    return (p.start, p.end, p.nominal_due, p.due_date, p.holidays_checked)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        # 1st–15th due the 25th: Fri Dec 25 (Christmas) → Sat, Sun, Mon Dec 28 (Boxing Day
        # observed) → Tue Dec 29.
        (D(2026, 12, 3), (D(2026, 12, 1), D(2026, 12, 15), D(2026, 12, 25), D(2026, 12, 29))),
        # 16th–end due the 10th of next month: Sun Jan 10, 2027 → Mon Jan 11.
        (D(2026, 12, 24), (D(2026, 12, 16), D(2026, 12, 31), D(2027, 1, 10), D(2027, 1, 11))),
        # Sun Jan 25, 2026 → Mon Jan 26.
        (D(2026, 1, 15), (D(2026, 1, 1), D(2026, 1, 15), D(2026, 1, 25), D(2026, 1, 26))),
        # February: 16th–28th due Tue Mar 10, 2026 (no roll).
        (D(2026, 2, 16), (D(2026, 2, 16), D(2026, 2, 28), D(2026, 3, 10), D(2026, 3, 10))),
        # Jun 16–30 due Fri Jul 10, 2026; Jun 1–15 due Thu Jun 25.
        (D(2026, 6, 30), (D(2026, 6, 16), D(2026, 6, 30), D(2026, 7, 10), D(2026, 7, 10))),
        (D(2026, 6, 1), (D(2026, 6, 1), D(2026, 6, 15), D(2026, 6, 25), D(2026, 6, 25))),
        # Sep 16–30 due Sat Oct 10 → Sun → Mon Oct 12 Thanksgiving → Tue Oct 13, 2026.
        (D(2026, 9, 20), (D(2026, 9, 16), D(2026, 9, 30), D(2026, 10, 10), D(2026, 10, 13))),
        # Dec 2027: 1st–15th due Sat Dec 25 → Sun → Mon 27 (Christmas observed) → Tue 28
        # (Boxing Day observed) → Wed Dec 29, 2027.
        (D(2027, 12, 15), (D(2027, 12, 1), D(2027, 12, 15), D(2027, 12, 25), D(2027, 12, 29))),
    ],
)
def test_accelerated_threshold_1_fixtures(day: dt.date, expected: tuple[dt.date, ...]) -> None:
    assert summary(T1, day) == (*expected, True)


@pytest.mark.parametrize(
    ("remitter_type", "day", "expected"),
    [
        # Regular: October 2026 due Sun Nov 15 → Mon Nov 16; November due Tue Dec 15.
        (
            "regular",
            D(2026, 10, 9),
            (D(2026, 10, 1), D(2026, 10, 31), D(2026, 11, 15), D(2026, 11, 16)),
        ),
        (
            "regular",
            D(2026, 11, 30),
            (D(2026, 11, 1), D(2026, 11, 30), D(2026, 12, 15), D(2026, 12, 15)),
        ),
        # Quarterly: Q4 2026 due Fri Jan 15, 2027; Q2 2026 due Wed Jul 15; Q1 due Wed Apr 15.
        (
            "quarterly",
            D(2026, 11, 13),
            (D(2026, 10, 1), D(2026, 12, 31), D(2027, 1, 15), D(2027, 1, 15)),
        ),
        (
            "quarterly",
            D(2026, 4, 1),
            (D(2026, 4, 1), D(2026, 6, 30), D(2026, 7, 15), D(2026, 7, 15)),
        ),
        (
            "quarterly",
            D(2026, 3, 31),
            (D(2026, 1, 1), D(2026, 3, 31), D(2026, 4, 15), D(2026, 4, 15)),
        ),
        # Threshold 2: Dec 22–31 → Jan 1 holiday, 2–3 weekend → Mon 4, Tue 5, Wed Jan 6, 2027.
        (
            "accelerated_2",
            D(2026, 12, 28),
            (D(2026, 12, 22), D(2026, 12, 31), D(2027, 1, 6), D(2027, 1, 6)),
        ),
        # Dec 15–21 (Mon) → Tue 22, Wed 23, Thu Dec 24.
        (
            "accelerated_2",
            D(2026, 12, 15),
            (D(2026, 12, 15), D(2026, 12, 21), D(2026, 12, 24), D(2026, 12, 24)),
        ),
        # Dec 8–14 (Mon) → 15, 16, Thu Dec 17; Dec 1–7 (Mon) → 8, 9, Thu Dec 10.
        (
            "accelerated_2",
            D(2026, 12, 8),
            (D(2026, 12, 8), D(2026, 12, 14), D(2026, 12, 17), D(2026, 12, 17)),
        ),
        (
            "accelerated_2",
            D(2026, 12, 7),
            (D(2026, 12, 1), D(2026, 12, 7), D(2026, 12, 10), D(2026, 12, 10)),
        ),
        # Dec 22–31, 2027 (Fri) → Mon Jan 3, 2028 is past the seeded calendars: weekends only.
    ],
)
def test_other_types(remitter_type: str, day: dt.date, expected: tuple[dt.date, ...]) -> None:
    assert summary(remitter_type, day) == (*expected, True)


def test_year_without_a_federal_calendar_rolls_weekends_and_says_so() -> None:
    # December 2027, regular: Sat Jan 15, 2028 → Mon Jan 17 (no 2028 calendar seeded).
    assert summary("regular", D(2027, 12, 1)) == (
        D(2027, 12, 1),
        D(2027, 12, 31),
        D(2028, 1, 15),
        D(2028, 1, 17),
        False,
    )
    p = period_containing("accelerated_2", D(2027, 12, 30))
    assert (p.end, p.due_date, p.holidays_checked) == (D(2027, 12, 31), D(2028, 1, 5), False)


def test_an_organisation_holiday_never_moves_a_cra_due_date() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    with org_context(org):
        OrgStatHoliday(
            organisation=org,
            jurisdiction="FED",
            action="add",
            name="Founders' day",
            date=D(2026, 12, 15),
            reason="Granted by the employer",
        ).save()
        assert period_containing("regular", D(2026, 11, 2)).due_date == D(2026, 12, 15)


def test_periods_in_order_and_period_starts() -> None:
    year = periods(T1, D(2026, 1, 1), D(2026, 12, 31))
    assert len(year) == 24 and year[0].start == D(2026, 1, 1) and year[-1].end == D(2026, 12, 31)
    assert len(periods(T2, D(2026, 12, 1), D(2026, 12, 31))) == 4
    assert len(periods("quarterly", D(2026, 2, 1), D(2026, 12, 31))) == 4
    assert [p.rolled for p in periods("regular", D(2026, 10, 1), D(2026, 11, 30))] == [True, False]
    assert period_containing("regular", D(2026, 10, 1)).as_dict()["due_date"] == "2026-11-16"
    assert is_period_start("quarterly", D(2026, 7, 1)) and not is_period_start(
        "quarterly", D(2026, 8, 1)
    )
    assert is_period_start(T2, D(2026, 3, 22)) and not is_period_start(T1, D(2026, 3, 22))


def test_profile_starts_on_a_period_start() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    with pytest.raises(RemittanceError) as refused:
        profile(org, "quarterly", D(2026, 2, 1))
    assert {e.code for e in refused.value.error_dict["effective_from"]} == {
        "remittances.profile.start_boundary"
    }
    assert "first day of a remitting period: 2026-01-01" in str(refused.value)
    assert profile(org, T1, D(2026, 2, 16)).effective_from == D(2026, 2, 16)


TYPES = st.sampled_from(list(RemitterType.values))
DAYS = st.dates(min_value=D(2026, 1, 1), max_value=D(2027, 11, 30))


@settings(max_examples=150, deadline=None)
@given(TYPES, DAYS)
def test_property_due_dates(remitter_type: str, day: dt.date) -> None:
    seed_rules()
    days = BusinessDays()
    p = period_containing(remitter_type, day, days)
    assert p.start <= day <= p.end
    # Contiguous: the next period starts the day after this one ends, the previous ends before.
    assert period_containing(remitter_type, p.end + dt.timedelta(days=1), days).start == (
        p.end + dt.timedelta(days=1)
    )
    assert period_containing(remitter_type, p.start - dt.timedelta(days=1), days).end == (
        p.start - dt.timedelta(days=1)
    )
    # Due after the period, on a business day; the roll is at most a long weekend + holidays.
    assert p.holidays_checked == days.checked(p.due_date)  # 2028 isn't seeded
    assert p.due_date > p.end and days.is_business_day(p.due_date)
    assert p.due_date.weekday() < 5
    assert 0 <= (p.due_date - p.nominal_due).days <= 4
    if remitter_type == T2:
        between = [p.end + dt.timedelta(days=n) for n in range(1, (p.due_date - p.end).days + 1)]
        assert sum(days.is_business_day(d) for d in between) == 3
    if remitter_type == T1:
        assert (p.start.day, p.nominal_due.day) in ((1, 25), (16, 10))
