"""N-13-T05 — statutory holiday pay calculator: lookback earnings ÷ divisor, average day's pay
variants, from the seeded ``StatPayRule`` data.

Acceptance: provincial fixtures match (ON, BC, AB, QC, NS, MB, SK, federal and the commission
variants). Also: each rule's window, overtime and other kinds left out, earnings outside the
window ignored, a pay period straddling the window spread over its days, the Alberta alternative
window end, rounding to the cent, no day worked, never negative, and the formula in words
(wireframe N-13.2).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.holidays.eligibility import scheduled_work_days
from numo9.holidays.models import HolidayError, StatPayRule, StatPayVariant, stat_pay_rule_for
from numo9.holidays.statpay import Earning, Window, lookback_window, stat_pay

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal
CANADA_DAY = D(2026, 7, 1)  # Wednesday
CHRISTMAS = D(2026, 12, 25)  # Friday


def rule(
    jurisdiction: str, day: dt.date = CANADA_DAY, variant: str = StatPayVariant.STANDARD
) -> StatPayRule:
    found = stat_pay_rule_for(jurisdiction, day, variant)
    assert found is not None
    return found


def weekdays(start: dt.date, end: dt.date) -> list[dt.date]:
    return [
        start + dt.timedelta(days=i)
        for i in range((end - start).days + 1)
        if (start + dt.timedelta(days=i)).weekday() < 5
    ]


# ---- windows -----------------------------------------------------------------------------------


def test_lookback_windows_per_rule() -> None:
    # 4 work weeks before the work week of the holiday (week from Sunday Jun 28)
    assert lookback_window(rule("ON"), CANADA_DAY) == Window(D(2026, 5, 31), D(2026, 6, 27))
    assert lookback_window(rule("QC"), CANADA_DAY) == Window(D(2026, 5, 31), D(2026, 6, 27))
    assert lookback_window(rule("FED"), CANADA_DAY) == Window(D(2026, 5, 31), D(2026, 6, 27))
    # an employer whose work week starts on Monday
    assert lookback_window(rule("ON"), CANADA_DAY, week_starts_on=0) == Window(
        D(2026, 6, 1), D(2026, 6, 28)
    )
    # 4 weeks immediately before the holiday
    for j in ("AB", "MB", "SK"):
        assert lookback_window(rule(j), CANADA_DAY) == Window(D(2026, 6, 3), D(2026, 6, 30)), j
    # 30 calendar days before
    for j in ("BC", "NS"):
        assert lookback_window(rule(j), CANADA_DAY) == Window(D(2026, 6, 1), D(2026, 6, 30)), j
    # 12 weeks before the holiday's week (commission)
    assert lookback_window(rule("FED", variant="commission"), CANADA_DAY) == Window(
        D(2026, 4, 5), D(2026, 6, 27)
    )
    # Alberta's alternative: the 4 weeks ending on the last day of the pay period before
    assert lookback_window(rule("AB"), CANADA_DAY, window_ending_on=D(2026, 6, 26)) == Window(
        D(2026, 5, 30), D(2026, 6, 26)
    )


# ---- provincial fixtures ----------------------------------------------------------------------


def test_on_wireframe_fixture_christmas() -> None:
    """Wireframe N-13.2: Maya Chen (5,600.00 + 0.00) ÷ 20 = 280.00; Priya Nair (2,400.00 +
    96.00) ÷ 20 = 124.80."""
    on = rule("ON", CHRISTMAS)
    window = lookback_window(on, CHRISTMAS)
    assert window == Window(D(2026, 11, 22), D(2026, 12, 19))
    days = weekdays(window.start, window.end)
    maya = Earning.spread(window.start, window.end, "regular", M("5600.00"), days)
    result = stat_pay(on, CHRISTMAS, maya)
    assert result.amount == M("280.00") and result.formula == "5,600.00 ÷ 20 = 280.00"
    priya = [
        *Earning.spread(window.start, window.end, "regular", M("2400.00"), days),
        *Earning.spread(window.start, window.end, "vacation_pay", M("96.00"), days),
        # outside the window or not counted by Ontario: ignored
        Earning(D(2026, 12, 21), "regular", M("500.00")),
        Earning(D(2026, 11, 21), "regular", M("500.00")),
        Earning(D(2026, 12, 1), "overtime", M("360.00")),
        Earning(D(2026, 12, 2), "stat_holiday_pay", M("120.00")),
    ]
    result = stat_pay(on, CHRISTMAS, priya)
    assert result.amount == M("124.80")
    assert result.formula == "(2,400.00 + 96.00) ÷ 20 = 124.80"
    assert result.by_kind == {"regular": M("2400.00"), "vacation_pay": M("96.00")}
    assert result.days_worked is None and result.divisor == 20


def test_qc_one_twentieth_of_four_complete_weeks() -> None:
    qc = rule("QC", CHRISTMAS)
    window = lookback_window(qc, CHRISTMAS)
    pay = Earning.spread(window.start, window.end, "regular", M("4800.00"))
    overtime = [Earning(D(2026, 12, 3), "overtime", M("300.00"))]
    result = stat_pay(qc, CHRISTMAS, [*pay, *overtime])
    assert result.amount == M("240.00") and result.formula == "4,800.00 ÷ 20 = 240.00"


def test_bc_average_days_pay_counts_paid_days_off() -> None:
    """BC example: average day's pay 150.00 — 20 days worked (3,000.00) + 2 paid vacation days
    (300.00) in the 30 days before; overtime left out."""
    bc = rule("BC")
    window = lookback_window(bc, CANADA_DAY)
    days = weekdays(window.start, window.end)  # 22 weekdays in June 2026
    worked, vacation = days[:20], days[20:]
    earnings = [
        *Earning.spread(window.start, window.end, "regular", M("3000.00"), worked),
        *Earning.spread(window.start, window.end, "vacation_pay", M("300.00"), vacation),
        Earning(days[0], "overtime", M("90.00")),
    ]
    result = stat_pay(bc, CANADA_DAY, earnings, worked_days=worked, paid_days_off=vacation)
    assert result.days_worked == 22 and result.amount == M("150.00")
    assert result.formula == "(3,000.00 + 300.00) ÷ 22 days worked = 150.00"


def test_ns_average_days_pay_official_example() -> None:
    """Nova Scotia's example: 2,040.00 over 17 days = 120.00 (regular commissions count)."""
    ns = rule("NS")
    window = lookback_window(ns, CANADA_DAY)
    days = weekdays(window.start, window.end)[:17]
    earnings = [
        *Earning.spread(window.start, window.end, "regular", M("1700.00"), days),
        *Earning.spread(window.start, window.end, "commission", M("340.00"), days),
    ]
    result = stat_pay(ns, CANADA_DAY, earnings, worked_days=days)
    assert result.amount == M("120.00") and result.days_worked == 17


def test_ab_average_daily_wage_and_alternative_window() -> None:
    ab = rule("AB")
    window = lookback_window(ab, CANADA_DAY)
    days = weekdays(window.start, window.end)[:16]
    earnings = Earning.spread(window.start, window.end, "regular", M("3200.00"), days)
    result = stat_pay(ab, CANADA_DAY, earnings, worked_days=days)
    assert result.amount == M("200.00") and result.days_worked == 16
    # paid days off don't count as days worked in Alberta's divisor
    result = stat_pay(ab, CANADA_DAY, earnings, worked_days=days, paid_days_off=[D(2026, 6, 30)])
    assert result.days_worked == 16
    # the employer's alternative window ends Fri Jun 26: Jun 29–30 drop out
    late = [
        Earning(D(2026, 6, 29), "regular", M("200.00")),
        Earning(D(2026, 6, 30), "regular", M("200.00")),
    ]
    alt = stat_pay(
        ab,
        CANADA_DAY,
        [*earnings, *late],
        worked_days=[*days, D(2026, 6, 29), D(2026, 6, 30)],
        window_ending_on=D(2026, 6, 26),
    )
    assert alt.window == Window(D(2026, 5, 30), D(2026, 6, 26))
    assert alt.total == M("3200.00") and alt.days_worked == 16


@pytest.mark.parametrize("jurisdiction", ["MB", "SK"])
def test_mb_sk_five_percent_of_four_weeks(jurisdiction: str) -> None:
    r = rule(jurisdiction)
    window = lookback_window(r, CANADA_DAY)
    earnings = [
        *Earning.spread(window.start, window.end, "regular", M("3800.00")),
        Earning(D(2026, 6, 15), "vacation_pay", M("200.00")),
        Earning(D(2026, 6, 16), "overtime", M("400.00")),
    ]
    result = stat_pay(r, CANADA_DAY, earnings)
    assert result.amount == M("200.00")  # 5 % of 4,000.00


def test_federal_excludes_the_holiday_week_and_overtime() -> None:
    fed = rule("FED")
    earnings = [
        *Earning.spread(D(2026, 5, 31), D(2026, 6, 27), "regular", M("4400.00")),
        Earning(D(2026, 6, 29), "regular", M("220.00")),  # the holiday's week
        Earning(D(2026, 6, 10), "overtime", M("330.00")),
    ]
    result = stat_pay(fed, CANADA_DAY, earnings)
    assert result.amount == M("220.00") and result.formula == "4,400.00 ÷ 20 = 220.00"


@pytest.mark.parametrize("jurisdiction", ["FED", "QC"])
def test_commission_one_sixtieth_of_twelve_weeks(jurisdiction: str) -> None:
    r = rule(jurisdiction, variant=StatPayVariant.COMMISSION)
    window = lookback_window(r, CANADA_DAY)
    earnings = [
        *Earning.spread(window.start, window.end, "regular", M("6000.00")),
        *Earning.spread(window.start, window.end, "commission", M("3600.00")),
    ]
    result = stat_pay(r, CANADA_DAY, earnings)
    assert result.amount == M("160.00")  # 9,600.00 ÷ 60
    assert result.formula == "(6,000.00 + 3,600.00) ÷ 60 = 160.00"


# ---- edge cases --------------------------------------------------------------------------------


def test_rounding_no_days_worked_and_never_negative() -> None:
    on = rule("ON")
    odd = [Earning(D(2026, 6, 10), "regular", M("1000.01"))]
    assert stat_pay(on, CANADA_DAY, odd).amount == M("50.00")  # 50.0005 → 50.00
    assert stat_pay(on, CANADA_DAY, [Earning(D(2026, 6, 10), "regular", M("1000.10"))]).amount == M(
        "50.01"
    )  # 50.005 → 50.01 (half up)
    assert stat_pay(on, CANADA_DAY, []).formula == "0.00 ÷ 20 = 0.00"
    bc = rule("BC")
    nothing = stat_pay(bc, CANADA_DAY, [Earning(D(2026, 6, 10), "regular", M("100"))])
    assert nothing.days_worked == 0 and nothing.amount == M("0.00")
    reversal = [Earning(D(2026, 6, 10), "regular", M("-400.00"))]
    assert stat_pay(on, CANADA_DAY, reversal).amount == M("0.00")


def test_unknown_earning_kind_refused() -> None:
    with pytest.raises(HolidayError) as error:
        stat_pay(rule("ON"), CANADA_DAY, [Earning(D(2026, 6, 10), "tips", M("10"))])
    assert next(iter(error.value.error_dict.values()))[0].code == "holidays.statpay.earning_kind"


def test_spread_adds_up_to_the_cent_and_keeps_references() -> None:
    parts = Earning.spread(D(2026, 6, 1), D(2026, 6, 14), "regular", M("1000.00"), reference="L1")
    assert len(parts) == 14 and sum(p.amount for p in parts) == M("1000.00")
    assert parts[0].amount == M("71.43") and parts[-1].amount == M("71.41")
    straddling = Earning.spread(
        D(2026, 5, 24), D(2026, 6, 6), "regular", M("1400.00"), reference="L1"
    )
    result = stat_pay(rule("ON"), CANADA_DAY, straddling)  # window from May 31: 7 of 14 days
    assert result.total == M("700.00") and set(result.references) == {"L1"}
    assert Earning.spread(D(2026, 6, 1), D(2026, 6, 2), "regular", M("1"), days=[]) == []


def test_rule_data_drives_the_amount() -> None:
    on = rule("ON")
    earnings = [Earning(D(2026, 6, 10), "regular", M("4000.00"))]
    assert stat_pay(on, CANADA_DAY, earnings).amount == M("200.00")
    on.divisor = M("25")
    on.save()
    assert stat_pay(on, CANADA_DAY, earnings).amount == M("160.00")


def test_schedule_helper_gives_the_bc_days_worked() -> None:
    bc = rule("BC")
    window = lookback_window(bc, CANADA_DAY)
    days = scheduled_work_days(window.start, window.end, "BC")
    assert len(days) == 22  # June 2026 has no BC statutory holiday
    earnings = Earning.spread(window.start, window.end, "regular", M("3300.00"), days)
    assert stat_pay(bc, CANADA_DAY, earnings, worked_days=days).amount == M("150.00")
