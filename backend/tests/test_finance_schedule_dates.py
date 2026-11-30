"""FN-02-T05 — payment-date generator: rrule by frequency, month-end clipping (31 Jan start →
28/29 Feb, 31 Mar), semi-monthly 15th and last day, business-day roll that never moves the
anchor. Checked against the reference date fixtures and every loan fixture's dates."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.finance.schedule import (
    FEDERAL_CALENDAR,
    PaymentFrequency,
    WeekendCalendar,
    payment_dates,
    roll_forward,
)
from tests import loan_reference_calculators as ref

DATES: dict[str, Any] = yaml.safe_load(
    (ref.FIXTURES.parent / "payment_dates.yaml").read_text(encoding="utf-8")
)
day = dt.date.fromisoformat


@pytest.mark.parametrize("case", DATES["cases"], ids=lambda c: c["name"])
def test_date_fixtures(case: dict[str, Any]) -> None:
    holidays = DATES["holiday_sets"].get(case.get("holidays", ""), [])
    got = payment_dates(
        day(case["first_payment_date"]),
        case["frequency"],
        case["count"],
        business_day_roll=case["business_day_roll"],
        calendar=WeekendCalendar.with_holidays(day(h) for h in holidays),
    )
    assert [p.due.isoformat() for p in got] == case["nominal"]
    paid = case.get("paid", case["nominal"])
    assert [p.date.isoformat() for p in got] == paid
    assert [p.n for p in got] == list(range(1, case["count"] + 1))


def test_31_january_start() -> None:
    got = [p.due for p in payment_dates(dt.date(2027, 1, 31), "monthly", 14)]
    assert got[:4] == [day("2027-01-31"), day("2027-02-28"), day("2027-03-31"), day("2027-04-30")]
    assert got[13] == day("2028-02-29")  # leap year
    assert all(d.day in (28, 29, 30, 31) for d in got)


@pytest.mark.parametrize("path", sorted(ref.FIXTURES.glob("*.yaml")), ids=lambda p: p.stem)
def test_loan_fixture_dates(path: Path) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    terms = data["terms"]
    if terms["payment_type"] == "line_of_credit":
        pytest.skip("statement dates, not a payment rule")
    lines = data["lines"]
    got = payment_dates(
        day(terms["first_payment_date"]),
        terms["payment_frequency"],
        terms["payments"],
        business_day_roll=terms["business_day_roll"],
        calendar=WeekendCalendar.with_holidays(day(h) for h in terms.get("holidays", [])),
    )[: len(lines)]
    assert [(p.date.isoformat(), p.due.isoformat()) for p in got] == [
        (ln["date"], ln.get("due", ln["date"])) for ln in lines
    ]


def test_roll_keeps_the_anchor() -> None:
    got = payment_dates(dt.date(2027, 1, 31), "quarterly", 4, business_day_roll=True)
    assert [(p.due, p.date) for p in got] == [
        (day("2027-01-31"), day("2027-02-01")),  # Sunday → Monday
        (day("2027-04-30"), day("2027-04-30")),
        (day("2027-07-31"), day("2027-08-02")),  # Saturday → Monday
        (day("2027-10-31"), day("2027-11-01")),  # Sunday → Monday; still the 31st after
    ]
    assert [p.rolled for p in got] == [True, False, True, True]


def test_default_calendar_is_federal() -> None:
    got = payment_dates(dt.date(2026, 12, 1), "monthly", 2, business_day_roll=True)
    assert got[1].due == day("2027-01-01") and got[1].date == day("2027-01-04")  # New Year
    assert roll_forward(day("2027-12-25")) == day("2027-12-29")  # Sat, Sun, Mon/Tue observed
    assert FEDERAL_CALENDAR.is_business_day(day("2027-12-24"))
    assert roll_forward(day("2027-12-25"), WeekendCalendar()) == day("2027-12-27")


def test_without_roll_weekends_stay() -> None:
    got = payment_dates(dt.date(2027, 1, 31), "monthly", 1)
    assert got[0].date == got[0].due == day("2027-01-31")  # a Sunday, roll off


def test_long_and_every_frequency() -> None:
    assert len(payment_dates(dt.date(2027, 1, 15), "monthly", 360)) == 360
    assert payment_dates(dt.date(2027, 1, 15), "monthly", 360)[-1].due == day("2056-12-15")
    for frequency in PaymentFrequency:
        start = dt.date(2027, 1, 15)
        got = payment_dates(start, frequency, frequency.per_year + 1)
        assert got[0].due == start
        assert got[-1].due == dt.date(2028, 1, 15) or frequency in (
            PaymentFrequency.WEEKLY,
            PaymentFrequency.BI_WEEKLY,
        )


def test_bad_input_is_refused_plainly() -> None:
    with pytest.raises(ValueError, match="15th and the last day"):
        payment_dates(dt.date(2027, 1, 10), "semi_monthly", 4)
    with pytest.raises(ValueError, match="between 1 and"):
        payment_dates(dt.date(2027, 1, 10), "monthly", 0)
    with pytest.raises(ValueError):
        payment_dates(dt.date(2027, 1, 10), "daily", 4)
