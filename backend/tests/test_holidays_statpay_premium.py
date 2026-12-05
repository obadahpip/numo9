"""N-13-T06 — premium pay for hours worked on a statutory holiday (multiplier + substitute day
option), from ``StatPayRule`` data; and the whole chain for one employee (eligibility → amount →
premium), the seam the pay-run integration (N-13-T09) calls.

Acceptance: 8 h on Canada Day at 1.5× + holiday pay. Also: wireframe N-13.2 (Priya Nair 6.0 h at
24.00 × 1.5 = 216.00), BC 2× after 12 h and regular pay when not qualified, Quebec wages +
indemnity, substitute day (straight time, holiday pay owed on the day off) where the rule allows
it and refused where it doesn't, not eligible → no holiday pay, pending, validation.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.holidays.eligibility import Attendance, EligibilityStatus, scheduled_work_days
from numo9.holidays.models import HolidayError, StatPayRule, stat_pay_rule_for
from numo9.holidays.premium import holiday_pay_for, holiday_premium
from numo9.holidays.statpay import Earning, lookback_window

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal
CANADA_DAY = D(2026, 7, 1)


def rule(jurisdiction: str, day: dt.date = CANADA_DAY) -> StatPayRule:
    found = stat_pay_rule_for(jurisdiction, day)
    assert found is not None
    return found


def code(error: HolidayError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def test_eight_hours_on_canada_day_at_time_and_a_half_plus_holiday_pay() -> None:
    """Acceptance: Ontario, 8 h on Canada Day at 25.00 → 8 × 25.00 × 1.5 = 300.00 premium +
    holiday pay 200.00 (4,000.00 in the 4 work weeks ÷ 20) = 500.00."""
    on = rule("ON")
    days = scheduled_work_days(D(2026, 5, 1), D(2026, 7, 31), "ON")
    attendance = Attendance(
        hire_date=D(2024, 3, 4),
        scheduled_days=days | {CANADA_DAY},
        worked_days=days | {CANADA_DAY},
    )
    window = lookback_window(on, CANADA_DAY)
    earnings = Earning.spread(window.start, window.end, "regular", M("4000.00"), days)
    result = holiday_pay_for(on, CANADA_DAY, attendance, earnings, M("8"), M("25.00"))
    assert result.eligibility.eligible and result.eligibility.worked_on_holiday
    assert result.stat_pay.amount == M("200.00")
    assert result.premium.premium == M("300.00")
    assert result.premium.holiday_pay == M("200.00")
    assert result.total == M("500.00")
    assert result.premium.multiplier == M("1.50")
    assert result.premium.formula == "8 h × 25.00 × 1.5 = 300.00 + holiday pay 200.00"


def test_wireframe_priya_six_hours_on_boxing_day_observed() -> None:
    p = holiday_premium(rule("ON", D(2026, 12, 28)), M("6.0"), M("24.00"), M("124.80"), True)
    assert p.premium == M("216.00") and p.holiday_pay == M("124.80") and p.total == M("340.80")


def test_substitute_day_pays_straight_time_and_owes_the_holiday_pay() -> None:
    p = holiday_premium(rule("ON"), M("8"), M("25.00"), M("200.00"), True, substitute_day=True)
    assert p.premium == M("200.00")  # 8 × 25.00 × 1
    assert p.holiday_pay == M("0.00") and p.substitute_day_pay == M("200.00")
    assert p.total == M("200.00")
    assert p.formula == "8 h × 25.00 × 1 = 200.00 (holiday pay 200.00 on the substitute day)"


def test_substitute_day_refused_where_the_rule_does_not_allow_it() -> None:
    for jurisdiction in ("BC", "SK"):
        with pytest.raises(HolidayError) as error:
            holiday_premium(rule(jurisdiction), M("8"), M("25"), M("150"), True, True)
        assert code(error.value) == "holidays.statpay.substitute_not_allowed"
    with pytest.raises(HolidayError) as error:
        holiday_premium(rule("ON"), M("8"), M("25"), M("0"), False, substitute_day=True)
    assert code(error.value) == "holidays.statpay.substitute_ineligible"


def test_bc_double_time_after_twelve_hours_and_regular_pay_when_not_qualified() -> None:
    """BC example: average day's pay 150.00; 14 h at 20.00 → 12 × 20 × 1.5 + 2 × 20 × 2 =
    360.00 + 80.00 = 440.00 + 150.00."""
    bc = rule("BC")
    p = holiday_premium(bc, M("14"), M("20.00"), M("150.00"), True)
    assert (p.hours_at_multiplier, p.hours_after_cap) == (M("12.00"), M("2.00"))
    assert p.premium == M("440.00") and p.total == M("590.00")
    assert p.formula == "12 h × 20.00 × 1.5 + 2 h × 20.00 × 2 = 440.00 + holiday pay 150.00"
    seven = holiday_premium(bc, M("7"), M("20.00"), M("150.00"), True)
    assert seven.premium == M("210.00") and seven.multiplier_after_cap is None
    not_qualified = holiday_premium(bc, M("8"), M("20.00"), M("150.00"), False)
    assert not_qualified.premium == M("160.00") and not_qualified.holiday_pay == M("0.00")


def test_quebec_wages_plus_indemnity_no_premium() -> None:
    p = holiday_premium(rule("QC"), M("8"), M("30.00"), M("240.00"), True)
    assert p.premium == M("240.00") and p.holiday_pay == M("240.00") and p.total == M("480.00")


def test_not_eligible_gets_premium_only() -> None:
    on = holiday_premium(rule("ON"), M("8"), M("25.00"), M("200.00"), False)
    assert on.premium == M("300.00") and on.holiday_pay == M("0.00")
    assert on.formula == "8 h × 25.00 × 1.5 = 300.00"
    ab = holiday_premium(rule("AB"), M("8"), M("25.00"), M("200.00"), False)  # not a regular day
    assert ab.premium == M("300.00") and ab.total == M("300.00")


def test_not_worked_eligible_gets_holiday_pay_only() -> None:
    p = holiday_premium(rule("FED"), M("0"), M("25.00"), M("220.00"), True)
    assert p.premium == M("0.00") and p.total == M("220.00")


def test_rule_data_drives_the_premium() -> None:
    on = rule("ON")
    on.premium_multiplier = M("2.00")
    on.save()
    assert holiday_premium(on, M("8"), M("25"), M("0"), True).premium == M("400.00")


def test_validation() -> None:
    with pytest.raises(HolidayError) as error:
        holiday_premium(rule("ON"), M("-1"), M("25"), M("0"), True)
    assert code(error.value) == "holidays.statpay.hours"
    with pytest.raises(HolidayError) as error:
        holiday_premium(rule("ON"), M("1"), M("-25"), M("0"), True)
    assert code(error.value) == "holidays.statpay.rate"


def test_chain_not_eligible_and_pending() -> None:
    on = rule("ON")
    days = scheduled_work_days(D(2026, 5, 1), D(2026, 7, 31), "ON")
    window = lookback_window(on, CANADA_DAY)
    earnings = Earning.spread(window.start, window.end, "regular", M("4000.00"), days)
    absent = Attendance(
        hire_date=D(2024, 3, 4),
        scheduled_days=days | {CANADA_DAY},
        worked_days=(days | {CANADA_DAY}) - {D(2026, 6, 30)},
    )
    result = holiday_pay_for(on, CANADA_DAY, absent, earnings, M("8"), M("25.00"))
    assert result.eligibility.codes == ["holidays.statpay.absent_before"]
    assert result.stat_pay.amount == M("200.00")  # computed, shown, but not paid
    assert result.premium.holiday_pay == M("0.00") and result.total == M("300.00")
    pending = Attendance(
        hire_date=D(2024, 3, 4),
        scheduled_days=days,
        worked_days=frozenset(d for d in days if d <= D(2026, 6, 30)),
        as_of=D(2026, 6, 30),
    )
    held = holiday_pay_for(on, CANADA_DAY, pending, earnings)
    assert held.eligibility.status == EligibilityStatus.PENDING
    assert held.total == M("0.00") and held.stat_pay.amount == M("200.00")
