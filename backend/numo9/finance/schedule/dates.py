"""Payment-date generator (FN-02-T05).

``payment_dates(first_payment_date, frequency, count, business_day_roll=…, calendar=…)`` lists
the ``count`` payment dates of a loan with ``dateutil.rrule``:

- **weekly / bi-weekly**: every 7 / 14 days from the first payment;
- **monthly / quarterly / annual**: every 1 / 3 / 12 months on the first payment's day of the
  month, **clipped to the month's last day** when the month is shorter — a 31 Jan start gives
  28 Feb (29 in a leap year), 31 Mar, 30 Apr, 31 May …; a 29 Feb start gives 28 Feb in common
  years. The day is never "lost": after a short month the next date is back on the 31st. (rrule
  ``BYMONTHDAY`` 28…day with ``BYSETPOS=-1`` — the latest of those days the month has.);
- **semi-monthly**: the 15th and the last day of each month; the first payment must be on one
  of them.

**Business-day roll** (a per-loan setting): a date on a Saturday, Sunday or holiday moves to the
next business day. Each ``PaymentDate`` keeps both: ``due`` (the contractual date, which anchors
the next one — a roll never shifts later payments) and ``date`` (when the payment is made). The
default calendar is the federal one of ``numo9.tax.holidays`` (weekends only for years without
holiday data); any object with ``is_business_day(day)`` can be passed. Periodic interest does not
change with a roll; daily-basis interest runs to the actual ``date`` (FN-02-T08).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from dateutil.rrule import MONTHLY, WEEKLY, rrule

from numo9.finance.schedule.rates import PaymentFrequency

#: Longest schedule the generator makes (weekly over 50 years); guards against runaway input.
MAX_PAYMENTS = 2600


class BusinessCalendar(Protocol):
    def is_business_day(self, day: dt.date) -> bool: ...


@dataclass(frozen=True)
class WeekendCalendar:
    """Saturdays, Sundays and the listed ``holidays`` are not business days."""

    holidays: frozenset[dt.date] = frozenset()

    @classmethod
    def with_holidays(cls, holidays: Iterable[dt.date]) -> WeekendCalendar:
        return cls(frozenset(holidays))

    def is_business_day(self, day: dt.date) -> bool:
        return day.weekday() < 5 and day not in self.holidays


@dataclass(frozen=True)
class _FederalCalendar:
    def is_business_day(self, day: dt.date) -> bool:
        from numo9.tax.holidays import calendar

        return calendar().is_business_day(day)


#: Federal statutory holidays (numo9/tax/data/holidays_ca.json) and weekends.
FEDERAL_CALENDAR: BusinessCalendar = _FederalCalendar()


@dataclass(frozen=True)
class PaymentDate:
    n: int  # 1-based payment number
    due: dt.date  # contractual date (anchors the schedule)
    date: dt.date  # date the payment is made: ``due`` rolled to a business day when the roll is on

    @property
    def rolled(self) -> bool:
        return self.date != self.due


def roll_forward(day: dt.date, calendar: BusinessCalendar = FEDERAL_CALENDAR) -> dt.date:
    """``day`` when it is a business day, else the next business day."""
    for _ in range(31):
        if calendar.is_business_day(day):
            return day
        day += dt.timedelta(days=1)
    raise ValueError(f"No business day within 31 days after {day.isoformat()}.")


def payment_dates(
    first_payment_date: dt.date,
    frequency: PaymentFrequency | str,
    count: int,
    *,
    business_day_roll: bool = False,
    calendar: BusinessCalendar | None = None,
) -> list[PaymentDate]:
    """The ``count`` payment dates from ``first_payment_date`` (see the module docstring)."""
    frequency = PaymentFrequency(frequency)
    if not 1 <= count <= MAX_PAYMENTS:
        raise ValueError(f"A schedule has between 1 and {MAX_PAYMENTS} payments, not {count}.")
    start = dt.datetime.combine(first_payment_date, dt.time())
    day = first_payment_date.day
    if frequency in (PaymentFrequency.WEEKLY, PaymentFrequency.BI_WEEKLY):
        interval = 1 if frequency is PaymentFrequency.WEEKLY else 2
        rule = rrule(WEEKLY, dtstart=start, interval=interval, count=count)
    elif frequency is PaymentFrequency.SEMI_MONTHLY:
        if day != 15 and day != _month_end(first_payment_date).day:
            raise ValueError(
                "Semi-monthly payments fall on the 15th and the last day of the month. "
                f"Choose the 15th or the last day for the first payment, not "
                f"{first_payment_date.isoformat()}."
            )
        rule = rrule(MONTHLY, dtstart=start, bymonthday=(15, -1), count=count)
    else:
        months = {PaymentFrequency.MONTHLY: 1, PaymentFrequency.QUARTERLY: 3}.get(frequency, 12)
        if day <= 28:
            rule = rrule(MONTHLY, dtstart=start, interval=months, bymonthday=day, count=count)
        else:  # 29th–31st: the latest of 28…day that the month has
            rule = rrule(
                MONTHLY,
                dtstart=start,
                interval=months,
                bymonthday=tuple(range(28, day + 1)),
                bysetpos=-1,
                count=count,
            )
    roll_with = (calendar or FEDERAL_CALENDAR) if business_day_roll else None
    out = []
    for n, when in enumerate(rule, start=1):
        due = when.date()
        out.append(PaymentDate(n, due, roll_forward(due, roll_with) if roll_with else due))
    return out


def _month_end(day: dt.date) -> dt.date:
    following = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return following - dt.timedelta(days=1)
