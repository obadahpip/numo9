"""Remitting periods and due dates per remitter type (N-07-T04).

``period_containing(remitter_type, day)`` → the ``RemittancePeriod`` a pay date belongs to;
``periods(remitter_type, start, end)`` → every period touching ``start … end``, in order;
``is_period_start(remitter_type, day)``.

The periods and the due-date rules come from the ``RemittanceRule`` data in force on the day
(N-07-T03); this module only applies them:

- **period** — the rule segment containing the day: a calendar quarter (``months = 3``) or the
  segment's days of the month (whole month, 1st–15th / 16th–end, 1st–7th / … / 22nd–end);
- **nominal due date** — ``day_of_month``: the rule's day of the month ``due_months_after``
  months after the month the period ends (clamped to the month's last day); ``working_days_after``:
  the n-th **working day** after the period's last day;
- **business-day adjustment** — a due date on a Saturday, Sunday or **federal statutory holiday**
  moves to the next business day: the CRA treats a payment received then as on time. Holidays
  come from the N-13 calendar (``numo9.holidays``) of jurisdiction ``FED``, platform days only —
  an organisation's own extra days off never move a CRA due date — and a holiday's observed day
  counts too (Boxing Day Sat 2026-12-26 → Mon 2026-12-28). Working days for threshold 2 skip the
  same days.

A year without a federal calendar is never read as "no holidays": the date is still moved past
weekends and the period says ``holidays_checked = False`` (the screens show "holidays not checked
for 2028"), so nobody mistakes it for a verified date.
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from .models import DueKind, RemittanceRule, rule_set

FEDERAL = "FED"
ONE_DAY = dt.timedelta(days=1)


def month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def add_months(year: int, month: int, count: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + count
    return index // 12, index % 12 + 1


@dataclass
class BusinessDays:
    """Saturdays, Sundays and federal statutory holidays (N-13 platform calendar, observed days
    included), read once per year."""

    _years: dict[int, frozenset[dt.date] | None] = field(default_factory=dict)

    def holidays(self, year: int) -> frozenset[dt.date] | None:
        if year not in self._years:
            from numo9.holidays.models import StatHoliday, StatHolidayCalendar

            found = StatHolidayCalendar.objects.filter(jurisdiction=FEDERAL, year=year).first()
            if found is None:
                self._years[year] = None
            else:
                days: set[dt.date] = set()
                for date, observed in StatHoliday.objects.filter(calendar=found).values_list(
                    "date", "observed_on"
                ):
                    days.update((date, observed))
                self._years[year] = frozenset(days)
        return self._years[year]

    def checked(self, day: dt.date) -> bool:
        """Whether ``day``'s year has a federal holiday calendar."""
        return self.holidays(day.year) is not None

    def is_business_day(self, day: dt.date) -> bool:
        if day.weekday() >= 5:
            return False
        return day not in (self.holidays(day.year) or frozenset())

    def roll(self, day: dt.date) -> dt.date:
        """``day`` itself when it is a business day, else the next one."""
        while not self.is_business_day(day):
            day += ONE_DAY
        return day

    def working_days_after(self, day: dt.date, count: int) -> dt.date:
        """The ``count``-th business day after ``day``."""
        found = 0
        while found < count:
            day += ONE_DAY
            if self.is_business_day(day):
                found += 1
        return day


@dataclass(frozen=True)
class RemittancePeriod:
    remitter_type: str
    start: dt.date
    end: dt.date
    nominal_due: dt.date
    due_date: dt.date
    holidays_checked: bool

    @property
    def rolled(self) -> bool:
        """The due date moved past a weekend or holiday."""
        return self.due_date != self.nominal_due

    def as_dict(self) -> dict[str, Any]:
        return {
            "remitter_type": self.remitter_type,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "nominal_due": self.nominal_due.isoformat(),
            "due_date": self.due_date.isoformat(),
            "rolled": self.rolled,
            "holidays_checked": self.holidays_checked,
        }


def _bounds(rule: RemittanceRule, day: dt.date) -> tuple[dt.date, dt.date]:
    if rule.months == 3:
        first = (day.month - 1) // 3 * 3 + 1
        return dt.date(day.year, first, 1), month_end(day.year, first + 2)
    last = month_end(day.year, day.month)
    end = last if rule.end_day is None else dt.date(day.year, day.month, rule.end_day)
    return dt.date(day.year, day.month, rule.start_day), end


def _due(rule: RemittanceRule, end: dt.date, days: BusinessDays) -> tuple[dt.date, dt.date, bool]:
    if rule.due_kind == DueKind.WORKING_DAYS_AFTER:
        due = days.working_days_after(end, rule.due_working_days or 0)
        checked = days.checked(end + ONE_DAY) and days.checked(due)
        return due, due, checked
    year, month = add_months(end.year, end.month, rule.due_months_after or 0)
    nominal = dt.date(year, month, min(rule.due_day or 1, month_end(year, month).day))
    due = days.roll(nominal)
    return nominal, due, days.checked(nominal) and days.checked(due)


def period_containing(
    remitter_type: str, day: dt.date, days: BusinessDays | None = None
) -> RemittancePeriod:
    """The remitting period of ``remitter_type`` containing ``day`` (module docstring)."""
    days = days or BusinessDays()
    for rule in rule_set(remitter_type, day):
        start, end = _bounds(rule, day)
        if start <= day <= end:
            nominal, due, checked = _due(rule, end, days)
            return RemittancePeriod(remitter_type, start, end, nominal, due, checked)
    raise AssertionError("rule_set covers every day of the month")  # pragma: no cover


def periods(
    remitter_type: str, start: dt.date, end: dt.date, days: BusinessDays | None = None
) -> list[RemittancePeriod]:
    """Every period of ``remitter_type`` that touches ``start … end``, in order."""
    days = days or BusinessDays()
    found: list[RemittancePeriod] = []
    cursor = start
    while cursor <= end:
        period = period_containing(remitter_type, cursor, days)
        found.append(period)
        cursor = period.end + ONE_DAY
    return found


def is_period_start(remitter_type: str, day: dt.date) -> bool:
    return period_containing(remitter_type, day).start == day
