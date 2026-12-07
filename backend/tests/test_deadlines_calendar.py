"""O-04-T03 — ``BusinessDayCalendar`` and the configurable roll rules. Acceptance: with the 2026
holiday tables (N-13 seed: federal and provincial), due dates on a holiday or weekend roll to the
right business day; the rule table decides the method and the calendars per deadline type."""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.deadlines.calendar import BusinessDayCalendar, Roller, roll_due
from numo9.deadlines.models import DeadlineRule, DeadlineType, RollMethod
from tests.deadline_helpers import seeded  # noqa: F401 - fixture

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date


@pytest.mark.parametrize(
    ("nominal", "expected", "reasons"),
    [
        (day(2026, 7, 1), day(2026, 7, 2), ["Canada Day"]),  # Wednesday holiday
        (day(2026, 1, 31), day(2026, 2, 2), ["weekend", "weekend"]),  # Saturday
        (day(2026, 5, 18), day(2026, 5, 19), ["Victoria Day"]),
        (day(2026, 9, 30), day(2026, 10, 1), ["National Day for Truth and Reconciliation"]),
        # Christmas (Fri), Sat, Sun, Boxing Day observed Mon 28 → Tue 29
        (
            day(2026, 12, 25),
            day(2026, 12, 29),
            ["Christmas Day", "weekend", "weekend", "Boxing Day"],
        ),
        (day(2026, 4, 30), day(2026, 4, 30), []),  # a business day stays
    ],
)
def test_federal_2026_rolls(nominal: dt.date, expected: dt.date, reasons: list[str]) -> None:
    rolled = BusinessDayCalendar(("FED",)).roll(nominal)
    assert rolled.date == expected
    assert rolled.nominal == nominal
    assert [s.reason for s in rolled.skipped] == reasons
    assert rolled.checked and rolled.rolled == (expected != nominal)


def test_seeded_rules_per_type() -> None:
    rules = {r.deadline_type: (r.roll, r.jurisdictions) for r in DeadlineRule.objects.all()}
    assert set(rules) == set(DeadlineType.values)
    assert rules["gst_hst_return"] == ("next_business_day", ["FED"])
    assert rules["qst_payment"] == ("next_business_day", ["FED", "QC"])
    assert rules["rl1"] == ("next_business_day", ["FED", "QC"])
    assert rules["engagement"] == ("none", [])


def test_quebec_holiday_rolls_qst_not_gst() -> None:
    fete = day(2026, 6, 24)  # Fête nationale (Wednesday)
    assert roll_due(DeadlineType.QST_RETURN, fete).date == day(2026, 6, 25)
    assert roll_due(DeadlineType.GST_HST_RETURN, fete).date == fete


def test_practice_dates_do_not_roll() -> None:
    saturday = day(2026, 8, 1)
    assert roll_due(DeadlineType.ENGAGEMENT, saturday).date == saturday
    assert roll_due(DeadlineType.CUSTOM, saturday).date == saturday


def test_rule_is_configurable() -> None:
    DeadlineRule.objects.filter(deadline_type="custom").update(
        roll=RollMethod.PREVIOUS_BUSINESS_DAY, jurisdictions=["ORG"]
    )
    # ORG = the organisation's province: Ontario's Family Day (Mon 16 Feb) → Fri 13 Feb
    assert Roller("ON").roll("custom", day(2026, 2, 16)).date == day(2026, 2, 13)
    assert Roller("BC").roll("custom", day(2026, 2, 14)).date == day(2026, 2, 13)
    DeadlineRule.objects.filter(deadline_type="t4").delete()  # no row → default next, federal
    assert roll_due("t4", day(2026, 2, 28)).date == day(2026, 3, 2)


def test_year_without_calendar_rolls_weekends_only_and_says_so() -> None:
    rolled = BusinessDayCalendar(("FED",)).roll(day(2031, 7, 1))  # Tuesday, no 2031 calendar
    assert rolled.date == day(2031, 7, 1) and not rolled.checked
    saturday = BusinessDayCalendar(("FED",)).roll(day(2031, 3, 1))
    assert saturday.date == day(2031, 3, 3) and not saturday.checked
    assert saturday.as_dict()["holidays_checked"] is False


def test_previous_and_next_business_day() -> None:
    calendar = BusinessDayCalendar(("FED", "QC"))
    assert calendar.next_business_day(day(2026, 6, 24)) == day(2026, 6, 25)
    assert calendar.previous_business_day(day(2026, 7, 1)) == day(2026, 6, 30)
    assert not calendar.is_business_day(day(2026, 12, 28))  # Boxing Day observed
