"""N-02-T03 — the period generator: rrule dates, the holiday rule on the pay date (N-13 calendar),
and the 27-pay-date year flagged.

Acceptance: bi-weekly 2026 periods correct (26 pay dates, Good Friday and Christmas moved to the
Thursday before); a Thursday bi-weekly schedule paying Jan 1, 2026 has 27 pay dates — the 27th
flagged, P stays 26. Property: no gaps, no overlaps, pay dates on business days, for any schedule.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.payroll import periods
from numo9.payroll.models import HolidayRule, PayFrequency, PaySchedule
from numo9.payroll.run_models import PERIODS_PER_YEAR
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import schedule

D = dt.date


def _org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.mark.django_db
def test_biweekly_2026_periods_are_correct() -> None:
    sched = schedule(_org(), holiday_jurisdiction="ON")
    year = periods.periods_paid_in(sched, 2026)
    assert len(year) == 26 and not periods.year_has_extra_period(sched, 2026)
    first = year[0]
    assert (first.start, first.end, first.pay_date, first.number) == (
        D(2025, 12, 21),
        D(2026, 1, 3),
        D(2026, 1, 9),
        1,
    )
    # Contiguous, 14 days each, numbered 1…26 of 26.
    for before, after in zip(year, year[1:], strict=False):
        assert after.start == before.end + dt.timedelta(days=1)
    assert {p.days for p in year} == {14}
    assert [p.number for p in year] == list(range(1, 27))
    assert {p.pay_dates_in_year for p in year} == {26}
    # The wireframe's run: period 25 of 26, Nov 22 – Dec 5, paid Friday Dec 11.
    p25 = year[24]
    assert (p25.start, p25.end, p25.pay_date, p25.adjusted) == (
        D(2026, 11, 22),
        D(2026, 12, 5),
        D(2026, 12, 11),
        False,
    )
    # Good Friday (Apr 3) and Christmas (Fri Dec 25) → the Thursday before.
    good_friday = year[6]
    assert (good_friday.nominal_pay_date, good_friday.pay_date) == (D(2026, 4, 3), D(2026, 4, 2))
    assert good_friday.moved_because == "holiday" and good_friday.holiday == "Good Friday"
    christmas = year[25]
    assert (christmas.nominal_pay_date, christmas.pay_date) == (D(2026, 12, 25), D(2026, 12, 24))
    assert christmas.holiday == "Christmas Day" and not christmas.extra
    body = christmas.as_dict()
    assert body["pay_date"] == "2026-12-24" and body["adjusted"] and body["extra"] is False


@pytest.mark.django_db
def test_27th_pay_date_is_flagged_and_p_stays_26() -> None:
    org = _org()
    sched = schedule(
        org,
        name="Thursday crew",
        anchor_date=D(2025, 12, 19),
        pay_date_offset_days=0,
        holiday_rule=HolidayRule.NONE,
        holiday_jurisdiction="ON",
    )
    year = periods.periods_paid_in(sched, 2026)
    assert len(year) == 27 and periods.year_has_extra_period(sched, 2026)
    assert (year[0].pay_date, year[-1].pay_date) == (D(2026, 1, 1), D(2026, 12, 31))
    assert [p.extra for p in year] == [False] * 26 + [True]
    assert year[-1].number == 27 and year[-1].pay_dates_in_year == 27
    assert sched.periods_per_year == 26 and year[-1].periods_per_year == 26
    # Next business day: Jan 1 → Fri Jan 2, still 27. Previous: Dec 31, 2025 → 26 in 2026.
    sched.holiday_rule = HolidayRule.NEXT_BUSINESS_DAY
    nxt = periods.periods_paid_in(sched, 2026)
    assert len(nxt) == 27 and nxt[0].pay_date == D(2026, 1, 2)
    assert nxt[0].moved_because == "holiday" and nxt[0].holiday == "New Year's Day"
    sched.holiday_rule = HolidayRule.PREVIOUS_BUSINESS_DAY
    prev = periods.periods_paid_in(sched, 2026)
    assert len(prev) == 26 and prev[0].pay_date == D(2026, 1, 15)
    assert periods.periods_paid_in(sched, 2025)[-1].pay_date == D(2025, 12, 31)


@pytest.mark.django_db
def test_weekend_moves_and_semi_monthly_monthly_windows() -> None:
    org = _org()
    semi = schedule(
        org,
        name="Semi-monthly office",
        frequency=PayFrequency.SEMI_MONTHLY,
        anchor_date=D(2026, 1, 1),
        pay_date_offset_days=0,
        holiday_jurisdiction="ON",
    )
    feb = periods.periods_between(semi, D(2026, 2, 1), D(2026, 2, 28))
    assert [(p.start, p.end) for p in feb] == [
        (D(2026, 2, 1), D(2026, 2, 15)),
        (D(2026, 2, 16), D(2026, 2, 28)),
    ]
    assert feb[0].pay_date == D(2026, 2, 13)  # Sun 15 → Fri 13
    assert feb[0].moved_because == "weekend"
    assert feb[1].pay_date == D(2026, 2, 27)  # Sat 28 → Fri 27
    semi.holiday_rule = HolidayRule.NEXT_BUSINESS_DAY
    assert periods.pay_date_for(semi, D(2026, 2, 28)) == D(2026, 3, 2)
    assert len(periods.periods_paid_in(semi, 2026)) == 24
    monthly = schedule(
        org,
        name="Monthly managers",
        frequency=PayFrequency.MONTHLY,
        anchor_date=D(2026, 1, 15),
        pay_date_offset_days=0,
        holiday_jurisdiction="ON",
    )
    first = periods.period_containing(monthly, D(2026, 2, 3))
    assert (first.start, first.end) == (D(2026, 1, 15), D(2026, 2, 14))
    assert first.pay_date == D(2026, 2, 13)  # Sat 14 → Fri 13
    assert len(periods.periods_paid_in(monthly, 2026)) == 12


@pytest.mark.django_db
def test_holiday_jurisdiction_falls_back_to_the_organisation_province() -> None:
    from numo9.orgsettings.models import OrganisationSettings
    from numo9.tenancy.context import org_context

    org = _org()
    sched = schedule(org)  # no jurisdiction of its own
    with org_context(org):
        OrganisationSettings.objects.update_or_create(
            organisation=org, defaults={"display_name": org.name, "physical_province": "QC"}
        )
    assert periods.jurisdiction_of(sched) == "QC"
    # Quebec: Good Friday is a holiday too → Apr 2.
    assert periods.pay_date_for(sched, D(2026, 3, 28)) == D(2026, 4, 2)


@pytest.mark.django_db
def test_a_year_without_calendar_skips_weekends_and_says_so() -> None:
    sched = schedule(_org(), holiday_jurisdiction="ON")
    found = periods.period_containing(sched, D(2029, 3, 1))
    assert found.calendar_missing
    assert found.pay_date.weekday() < 5


@pytest.mark.django_db
def test_upcoming_lists_the_next_pay_dates() -> None:
    sched = schedule(_org(), holiday_jurisdiction="ON")
    nxt = periods.upcoming(sched, D(2026, 12, 1), 6)
    assert [p.pay_date for p in nxt] == [
        D(2026, 12, 11),
        D(2026, 12, 24),
        D(2027, 1, 8),
        D(2027, 1, 22),
        D(2027, 2, 5),
        D(2027, 2, 19),
    ]
    assert [(p.number, p.pay_dates_in_year) for p in nxt[:3]] == [(25, 26), (26, 26), (1, 26)]


# ---- property: no gaps, no overlaps --------------------------------------------------------


def _fake_days_off(day: dt.date) -> bool:
    """A deterministic holiday set (1st of each month, Dec 25 and 26)."""
    return day.day == 1 or (day.month == 12 and day.day in (25, 26))


@st.composite
def schedules(draw: Any) -> PaySchedule:
    frequency = draw(st.sampled_from(PayFrequency.values))
    anchor = draw(st.dates(min_value=D(2015, 1, 1), max_value=D(2035, 12, 31)))
    if frequency == PayFrequency.SEMI_MONTHLY:
        anchor = anchor.replace(day=draw(st.sampled_from([1, 16])))
    if frequency == PayFrequency.MONTHLY:
        anchor = anchor.replace(day=min(anchor.day, 28))
    return PaySchedule(
        name="Property",
        frequency=frequency,
        periods_per_year=PERIODS_PER_YEAR[frequency],
        anchor_date=anchor,
        pay_date_offset_days=draw(st.integers(min_value=-7, max_value=31)),
        holiday_rule=draw(st.sampled_from(HolidayRule.values)),
    )


LENGTHS: dict[str, set[int]] = {
    PayFrequency.WEEKLY: {7},
    PayFrequency.BIWEEKLY: {14},
    PayFrequency.SEMI_MONTHLY: {13, 14, 15, 16},
    PayFrequency.MONTHLY: {28, 29, 30, 31},
}


@settings(max_examples=150, deadline=None)
@given(sched=schedules(), start=st.dates(min_value=D(2016, 1, 1), max_value=D(2034, 1, 1)))
def test_property_no_gaps_no_overlaps(sched: PaySchedule, start: dt.date) -> None:
    end = start + dt.timedelta(days=400)
    found = periods.periods_between(sched, start, end, days_off=_fake_days_off)
    assert found[0].start <= start <= found[0].end
    assert found[-1].start <= end <= found[-1].end
    for before, after in zip(found, found[1:], strict=False):
        assert after.start == before.end + dt.timedelta(days=1)  # no gap, no overlap
        assert after.pay_date >= before.pay_date
    for period in found:
        assert period.days in LENGTHS[sched.frequency]
        assert period.nominal_pay_date == period.end + dt.timedelta(days=sched.pay_date_offset_days)
        if sched.holiday_rule != HolidayRule.NONE:
            assert period.pay_date.weekday() < 5 and not _fake_days_off(period.pay_date)
            assert abs((period.pay_date - period.nominal_pay_date).days) <= 7
        else:
            assert period.pay_date == period.nominal_pay_date
        assert 1 <= period.number <= period.pay_dates_in_year


@settings(max_examples=60, deadline=None)
@given(sched=schedules(), year=st.integers(min_value=2017, max_value=2034))
def test_property_pay_dates_per_year(sched: PaySchedule, year: int) -> None:
    paid = periods.periods_paid_in(sched, year, days_off=_fake_days_off)
    assert all(p.pay_date.year == year for p in paid)
    assert [p.number for p in paid] == list(range(1, len(paid) + 1))
    p = sched.periods_per_year
    if sched.holiday_rule == HolidayRule.NONE:
        if sched.frequency in (PayFrequency.WEEKLY, PayFrequency.BIWEEKLY):
            assert len(paid) in (p, p + 1)
            assert periods.year_has_extra_period(sched, year, days_off=_fake_days_off) == (
                len(paid) == p + 1
            )
        else:
            assert len(paid) == p
    else:  # a pay date can cross New Year when it moves
        assert p - 1 <= len(paid) <= p + 2
    assert [x.extra for x in paid] == [i > p for i in range(1, len(paid) + 1)]
