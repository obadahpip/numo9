"""N-13-T04 — statutory holiday pay eligibility evaluator, driven by ``StatPayRule`` data.

Acceptance: ON fixture eligible / ineligible cases pass. Also: the other seeded provinces'
conditions (BC service + 15 of 30, AB 5 of 9 regular day + 30 days in 12 months, SK and federal
without a day-before / day-after rule), part-time schedules, a weekend holiday's observed day in
the schedule, "pending" before the first day after, a rule edit changing the answer (data, not
code), and worked days read from approved J-02 timesheets.
"""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.holidays.eligibility import (
    Attendance,
    EligibilityStatus,
    evaluate,
    scheduled_work_days,
    worked_days_from_timesheets,
)
from numo9.holidays.models import StatPayRule, stat_pay_rule_for
from numo9.tenancy.context import org_context
from numo9.timesheets.models import TimeEntryStatus
from tests.timesheet_helpers import books, entry

pytestmark = pytest.mark.django_db
D = dt.date
CANADA_DAY = D(2026, 7, 1)  # Wednesday
WINDOW = (D(2026, 5, 1), D(2026, 7, 31))
HIRED = D(2024, 3, 4)


def rule(jurisdiction: str, day: dt.date = CANADA_DAY) -> StatPayRule:
    found = stat_pay_rule_for(jurisdiction, day)
    assert found is not None
    return found


def full_time(
    jurisdiction: str = "ON",
    holiday: dt.date = CANADA_DAY,
    absent: frozenset[dt.date] = frozenset(),
    excused: frozenset[dt.date] = frozenset(),
    hire_date: dt.date = HIRED,
    **extra: object,
) -> Attendance:
    """A Monday–Friday employee who worked every scheduled day of May–July 2026 except
    ``absent`` / ``excused``."""
    start, end = WINDOW
    scheduled = scheduled_work_days(start, end, jurisdiction)
    worked = frozenset(d for d in scheduled if d not in absent | excused and d >= hire_date)
    return Attendance(
        hire_date=hire_date,
        scheduled_days=frozenset(d for d in scheduled if d >= hire_date),
        worked_days=worked,
        excused_days=excused,
        **extra,  # type: ignore[arg-type]
    )


# ---- Ontario fixture ---------------------------------------------------------------------------


def test_on_worked_the_days_before_and_after_is_eligible() -> None:
    result = evaluate(rule("ON"), CANADA_DAY, full_time())
    assert result.status == EligibilityStatus.ELIGIBLE and result.eligible
    assert result.reasons == () and not result.worked_on_holiday
    assert result.regular_work_day is None  # Ontario has no regular-day test


def test_on_absent_without_reason_the_day_before_is_not_eligible() -> None:
    result = evaluate(rule("ON"), CANADA_DAY, full_time(absent=frozenset({D(2026, 6, 30)})))
    assert result.status == EligibilityStatus.NOT_ELIGIBLE
    assert result.codes == ["holidays.statpay.absent_before"]
    assert result.reasons[0].day == D(2026, 6, 30)
    assert "2026-06-30" in result.reasons[0].message


def test_on_absent_without_reason_the_day_after_is_not_eligible() -> None:
    result = evaluate(rule("ON"), CANADA_DAY, full_time(absent=frozenset({D(2026, 7, 2)})))
    assert result.codes == ["holidays.statpay.absent_after"]


def test_on_absence_with_reasonable_cause_keeps_eligibility() -> None:
    result = evaluate(rule("ON"), CANADA_DAY, full_time(excused=frozenset({D(2026, 6, 30)})))
    assert result.eligible


def test_on_new_employee_has_no_qualifying_period() -> None:
    result = evaluate(rule("ON"), CANADA_DAY, full_time(hire_date=D(2026, 6, 29)))
    assert result.eligible


def test_on_not_employed_on_the_holiday() -> None:
    hired_after = evaluate(rule("ON"), CANADA_DAY, full_time(hire_date=D(2026, 7, 6)))
    assert "holidays.statpay.not_employed" in hired_after.codes
    left = evaluate(rule("ON"), CANADA_DAY, full_time(termination_date=D(2026, 6, 30)))
    assert left.status == EligibilityStatus.NOT_ELIGIBLE
    assert "holidays.statpay.not_employed" in left.codes


def test_on_scheduled_on_the_holiday_and_absent_is_not_eligible() -> None:
    base = full_time()
    scheduled_on_holiday = Attendance(
        hire_date=base.hire_date,
        scheduled_days=base.scheduled_days | {CANADA_DAY},
        worked_days=base.worked_days,
    )
    assert evaluate(rule("ON"), CANADA_DAY, scheduled_on_holiday).codes == [
        "holidays.statpay.no_show"
    ]
    worked = Attendance(
        hire_date=base.hire_date,
        scheduled_days=base.scheduled_days | {CANADA_DAY},
        worked_days=base.worked_days | {CANADA_DAY},
    )
    result = evaluate(rule("ON"), CANADA_DAY, worked)
    assert result.eligible and result.worked_on_holiday


def test_on_pending_until_the_first_day_after_has_happened() -> None:
    attendance = full_time(as_of=D(2026, 6, 30))
    result = evaluate(rule("ON"), CANADA_DAY, attendance)
    # worked_days includes Jul 2 in the fixture; a run before that day knows only up to as_of
    known = Attendance(
        hire_date=attendance.hire_date,
        scheduled_days=attendance.scheduled_days,
        worked_days=frozenset(d for d in attendance.worked_days if d <= D(2026, 6, 30)),
        as_of=D(2026, 6, 30),
    )
    assert result.eligible
    pending = evaluate(rule("ON"), CANADA_DAY, known)
    assert pending.status == EligibilityStatus.PENDING
    assert pending.codes == ["holidays.statpay.after_pending"]
    assert pending.reasons[0].day == D(2026, 7, 2)
    # absent the day before as well: not eligible, whatever happens after
    absent = Attendance(
        hire_date=known.hire_date,
        scheduled_days=known.scheduled_days,
        worked_days=known.worked_days - {D(2026, 6, 30)},
        as_of=D(2026, 6, 30),
    )
    assert evaluate(rule("ON"), CANADA_DAY, absent).status == EligibilityStatus.NOT_ELIGIBLE


def test_on_christmas_last_day_before_and_first_after_skip_the_boxing_day_day_off() -> None:
    """Wireframe N-13.2: absent without reason on Dec 24 → not eligible for Christmas Day; the
    first scheduled day after Christmas is Tue Dec 29 (Mon Dec 28 is Boxing Day's day off)."""
    start, end = D(2026, 12, 1), D(2027, 1, 15)
    scheduled = scheduled_work_days(start, end, "ON")
    assert D(2026, 12, 28) not in scheduled and D(2027, 1, 1) not in scheduled
    absent_24 = Attendance(
        hire_date=D(2025, 1, 6),
        scheduled_days=scheduled,
        worked_days=scheduled - {D(2026, 12, 24)},
    )
    christmas = evaluate(rule("ON", D(2026, 12, 25)), D(2026, 12, 25), absent_24)
    assert christmas.codes == ["holidays.statpay.absent_before"]
    assert christmas.reasons[0].day == D(2026, 12, 24)
    # Boxing Day's day off (Mon Dec 28): Dec 24 is also its last scheduled day before (Dec 25 and
    # 26 aren't scheduled) — not eligible either; New Year's Day: last scheduled day Dec 31.
    boxing = evaluate(rule("ON", D(2026, 12, 28)), D(2026, 12, 28), absent_24)
    assert boxing.codes == ["holidays.statpay.absent_before"]
    assert evaluate(rule("ON", D(2027, 1, 1)), D(2027, 1, 1), absent_24).eligible
    absent_29 = Attendance(
        hire_date=D(2025, 1, 6),
        scheduled_days=scheduled,
        worked_days=scheduled - {D(2026, 12, 29)},
    )
    assert evaluate(rule("ON", D(2026, 12, 25)), D(2026, 12, 25), absent_29).codes == [
        "holidays.statpay.absent_after"
    ]


def test_on_part_time_schedule_uses_their_own_scheduled_days() -> None:
    """Part-time Mon / Wed / Fri: around Canada Day (Wed) the adjacent days are Mon Jun 29 and
    Fri Jul 3 — not working Tue Jun 30 or Thu Jul 2 changes nothing."""
    days = scheduled_work_days(*WINDOW, "ON", work_week={0, 2, 4})
    attendance = Attendance(hire_date=D(2025, 9, 1), scheduled_days=days, worked_days=days)
    assert evaluate(rule("ON"), CANADA_DAY, attendance).eligible
    missed_monday = Attendance(
        hire_date=D(2025, 9, 1), scheduled_days=days, worked_days=days - {D(2026, 6, 29)}
    )
    result = evaluate(rule("ON"), CANADA_DAY, missed_monday)
    assert result.codes == ["holidays.statpay.absent_before"]
    assert result.reasons[0].day == D(2026, 6, 29)


def test_rule_data_drives_the_answer() -> None:
    on = rule("ON")
    absent = full_time(absent=frozenset({D(2026, 6, 30)}))
    assert not evaluate(on, CANADA_DAY, absent).eligible
    on.requires_adjacent_days = False
    on.save()
    assert evaluate(on, CANADA_DAY, absent).eligible


# ---- other provinces ---------------------------------------------------------------------------


def test_bc_service_and_15_of_30_days() -> None:
    bc = rule("BC")
    assert evaluate(bc, CANADA_DAY, full_time("BC")).eligible
    new = evaluate(bc, CANADA_DAY, full_time("BC", hire_date=D(2026, 6, 15)))
    assert new.codes == ["holidays.statpay.service", "holidays.statpay.qualifying"]
    # 10 days worked + 5 paid vacation days in the 30 days before: qualifies (worked or paid)
    window = [D(2026, 6, 1) + dt.timedelta(days=i) for i in range(30)]
    weekdays = [d for d in window if d.weekday() < 5]
    worked, vacation = frozenset(weekdays[-10:]), frozenset(weekdays[-15:-10])
    paid = Attendance(hire_date=D(2025, 1, 6), worked_days=worked, paid_days_off=vacation)
    assert evaluate(bc, CANADA_DAY, paid).eligible
    short = Attendance(
        hire_date=D(2025, 1, 6), worked_days=worked, paid_days_off=vacation - {min(vacation)}
    )
    result = evaluate(bc, CANADA_DAY, short)
    assert result.codes == ["holidays.statpay.qualifying"]
    assert "14 of the 30 days" in result.reasons[0].message
    # BC has no day-before / day-after rule
    assert evaluate(bc, CANADA_DAY, full_time("BC", absent=frozenset({D(2026, 6, 30)}))).eligible


def test_ab_regular_work_day_5_of_9_weeks() -> None:
    ab = rule("AB")
    assert evaluate(ab, CANADA_DAY, full_time("AB")).regular_work_day is True
    # Works Mondays, Tuesdays, Thursdays always; Wednesdays in only 4 of the 9 weeks before
    days = scheduled_work_days(D(2026, 1, 1), D(2026, 7, 31), "AB", work_week={0, 1, 3})
    wednesdays = frozenset(CANADA_DAY - dt.timedelta(weeks=k) for k in (1, 3, 5, 7))
    four = Attendance(hire_date=D(2026, 1, 5), scheduled_days=days, worked_days=days | wednesdays)
    result = evaluate(ab, CANADA_DAY, four)
    assert result.codes == ["holidays.statpay.not_regular_day"]
    assert result.regular_work_day is False
    five = Attendance(
        hire_date=D(2026, 1, 5),
        scheduled_days=days,
        worked_days=days | wednesdays | {CANADA_DAY - dt.timedelta(weeks=9)},
    )
    assert evaluate(ab, CANADA_DAY, five).eligible
    # 30 work days in the 12 months before
    new = evaluate(ab, CANADA_DAY, full_time("AB", hire_date=D(2026, 6, 1)))
    assert "holidays.statpay.qualifying" in new.codes


def test_sk_and_federal_have_no_day_before_or_after_rule() -> None:
    absent = frozenset({D(2026, 6, 30), D(2026, 7, 2)})
    assert evaluate(rule("SK"), CANADA_DAY, full_time("SK", absent=absent)).eligible
    assert evaluate(rule("FED"), CANADA_DAY, full_time("FED", absent=absent)).eligible
    assert evaluate(rule("FED"), CANADA_DAY, full_time("FED", hire_date=D(2026, 6, 30))).eligible


@pytest.mark.parametrize("jurisdiction", ["QC", "NS", "MB"])
def test_day_before_rule_in_qc_ns_mb(jurisdiction: str) -> None:
    r = rule(jurisdiction)
    assert evaluate(r, CANADA_DAY, full_time(jurisdiction)).eligible
    absent = evaluate(r, CANADA_DAY, full_time(jurisdiction, absent=frozenset({D(2026, 6, 30)})))
    assert "holidays.statpay.absent_before" in absent.codes


# ---- timesheets (J-02) -------------------------------------------------------------------------


def test_worked_days_from_approved_timesheets() -> None:
    b = books()

    def approved(who: str, day: dt.date, minutes: int, status: str = "approved") -> None:
        made = entry(b[who], b["reno"], day, minutes)
        with org_context(b["org"]):
            made.status = status
            made.save()

    approved("alex", D(2026, 6, 29), 480)
    approved("alex", D(2026, 6, 30), 240)
    approved("alex", D(2026, 6, 30), 240, TimeEntryStatus.BILLED)
    entry(b["alex"], b["reno"], D(2026, 7, 2), 480)  # draft: not counted
    approved("alex", D(2026, 7, 3), 480, TimeEntryStatus.SUBMITTED)  # not approved yet
    approved("jo", D(2026, 7, 3), 480)  # someone else
    days = worked_days_from_timesheets(b["alex"], D(2026, 6, 1), D(2026, 7, 31), b["org"])
    assert days == {D(2026, 6, 29), D(2026, 6, 30)}
    attendance = Attendance(
        hire_date=D(2026, 1, 5),
        scheduled_days=frozenset({D(2026, 6, 30), D(2026, 7, 2)}),
        worked_days=days,
    )
    assert evaluate(rule("ON"), CANADA_DAY, attendance).codes == ["holidays.statpay.absent_after"]
