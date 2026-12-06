"""Working days of a leave request (M-03-T07 seam for M-03-T08).

``count(worker, start, end, starts_afternoon=…, ends_morning=…)`` → ``WorkingDays``: the days of
leave a request takes, in total and per calendar year (a request across the year end is split
per year: each year's "taken" entry is posted in its own year). A half day counts 0.5.

**Seam — replaced by M-03-T08.** Today a working day is a weekday (Monday–Friday);
``statutory_holidays(worker, start, end)`` returns no holiday, so statutory holidays are **not
yet excluded**. M-03-T08 implements ``statutory_holidays`` from the N-13 statutory-holiday
calendar of the worker's province of employment (an observed holiday counts on its observed day)
— that is the only function to change: every caller (requests, the balance preview) counts
through ``count``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

HALF = Decimal("0.5")
ONE = Decimal("1")


@dataclass(frozen=True)
class WorkingDays:
    days: Decimal
    by_year: dict[int, Decimal] = field(default_factory=dict)
    dates: tuple[dt.date, ...] = ()


def statutory_holidays(worker: Any, start: dt.date, end: dt.date) -> set[dt.date]:
    """The statutory holidays of the worker's province between ``start`` and ``end``.

    M-03-T08: read the N-13 calendar (``StatHolidayCalendar``) of the province of employment on
    each day. Until then: none (weekdays only)."""
    return set()


def is_working_day(day: dt.date, holidays: set[dt.date]) -> bool:
    return day.weekday() < 5 and day not in holidays


def count(
    worker: Any,
    start: dt.date,
    end: dt.date,
    *,
    starts_afternoon: bool = False,
    ends_morning: bool = False,
) -> WorkingDays:
    """The working days from ``start`` to ``end`` (both included) — module docstring."""
    if end < start:
        return WorkingDays(Decimal("0"))
    holidays = statutory_holidays(worker, start, end)
    by_year: dict[int, Decimal] = {}
    dates: list[dt.date] = []
    day = start
    while day <= end:
        if is_working_day(day, holidays):
            share = ONE
            if day == start and starts_afternoon:
                share -= HALF
            if day == end and ends_morning:
                share -= HALF
            if share > 0:
                by_year[day.year] = by_year.get(day.year, Decimal("0")) + share
                dates.append(day)
        day += dt.timedelta(days=1)
    return WorkingDays(sum(by_year.values(), Decimal("0")), by_year, tuple(dates))


__all__ = ["WorkingDays", "count", "is_working_day", "statutory_holidays"]
