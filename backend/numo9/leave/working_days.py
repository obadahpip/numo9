"""Working days of a leave request (M-03-T08).

``count(worker, start, end, starts_afternoon=…, ends_morning=…, jurisdiction=…)`` →
``WorkingDays``: the days of leave a request takes, in total and per calendar year (a request
across the year end is split per year: each year's "taken" entry is posted in its own year). A
half day counts 0.5.

A working day is a weekday (Monday–Friday) that is not a **statutory holiday** of the worker's
province of employment on that day — read from the N-13 calendar
(``numo9.holidays.services.days_off_between``, with the organisation's own added / hidden days).
A holiday counts on its date **and** on its observed day off (Boxing Day Sat 2026-12-26 →
Mon 2026-12-28 is not a working day in Ontario), so a Monday–Friday request over Victoria Day
(2026-05-18 … 22, Ontario) takes 4 days, not 5.

- the province comes from the worker's province history (``WorkerProvinceHistory``, M-01-T04):
  a request across a move uses each province's calendar on its own days; days before the first
  history row use the worker's first (or current) province;
- ``jurisdiction="FED"`` (a policy following the *Canada Labour Code*: a federally regulated
  employer) reads the federal calendar instead of the province's;
- a year with no calendar is refused with ``holidays.calendar_missing`` — a missing year is never
  read as "no holidays" (N-13 rule).

Every caller (requests, the balance preview, the APIs) counts through ``count``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from numo9.holidays.services import HolidayCalendarMissing, days_off_between
from numo9.tenancy.context import org_context

from .models import FEDERAL, LeaveError

HALF = Decimal("0.5")
ONE = Decimal("1")
DAY = dt.timedelta(days=1)


@dataclass(frozen=True)
class WorkingDays:
    days: Decimal
    by_year: dict[int, Decimal] = field(default_factory=dict)
    dates: tuple[dt.date, ...] = ()
    holidays: tuple[dt.date, ...] = ()  # weekdays not counted because they are days off


def province_segments(
    worker: Any, start: dt.date, end: dt.date
) -> list[tuple[dt.date, dt.date, str]]:
    """``[(from, to, province)]`` covering ``start`` … ``end`` from the worker's province history
    (days outside every row take the nearest row's province, or the current one)."""
    from numo9.people.models import WorkerProvinceHistory

    fallback = worker.province_of_employment
    rows: list[Any] = []
    if getattr(worker, "pk", None):
        with org_context(worker.organisation):  # the worker's own organisation
            rows = list(
                WorkerProvinceHistory.objects.filter(worker=worker).order_by("effective_from")
            )
    if not rows:
        return [(start, end, fallback)]
    segments: list[tuple[dt.date, dt.date, str]] = []
    day = start
    while day <= end:
        current = rows[0].province
        stop = end
        for row in rows:
            if row.effective_from <= day and (row.effective_to is None or row.effective_to >= day):
                current = row.province
                if row.effective_to is not None:
                    stop = min(end, row.effective_to)
                break
            if row.effective_from > day:
                # Before this row (a gap or before the hire row): the previous row's province,
                # up to the day before this row starts.
                stop = min(end, row.effective_from - DAY)
                break
            current = row.province
        if segments and segments[-1][2] == current and segments[-1][1] + DAY == day:
            segments[-1] = (segments[-1][0], stop, current)
        else:
            segments.append((day, stop, current))
        day = stop + DAY
    return segments


def statutory_holidays(
    worker: Any, start: dt.date, end: dt.date, jurisdiction: str = ""
) -> set[dt.date]:
    """The statutory holidays (and observed days off) of the worker between ``start`` and
    ``end`` — module docstring."""
    if end < start:
        return set()
    organisation = getattr(worker, "organisation", None)
    try:
        if jurisdiction == FEDERAL:
            return days_off_between(start, end, FEDERAL, organisation)
        off: set[dt.date] = set()
        for seg_start, seg_end, province in province_segments(worker, start, end):
            off |= days_off_between(seg_start, seg_end, province, organisation)
        return off
    except HolidayCalendarMissing as missing:
        raise LeaveError.on("start_date", str(missing), HolidayCalendarMissing.code) from missing


def is_working_day(day: dt.date, holidays: set[dt.date]) -> bool:
    return day.weekday() < 5 and day not in holidays


def count(
    worker: Any,
    start: dt.date,
    end: dt.date,
    *,
    starts_afternoon: bool = False,
    ends_morning: bool = False,
    jurisdiction: str = "",
) -> WorkingDays:
    """The working days from ``start`` to ``end`` (both included) — module docstring."""
    if end < start:
        return WorkingDays(Decimal("0"))
    holidays = statutory_holidays(worker, start, end, jurisdiction)
    by_year: dict[int, Decimal] = {}
    dates: list[dt.date] = []
    skipped: list[dt.date] = []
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
        elif day.weekday() < 5:
            skipped.append(day)
        day += DAY
    return WorkingDays(sum(by_year.values(), Decimal("0")), by_year, tuple(dates), tuple(skipped))


__all__ = ["WorkingDays", "count", "is_working_day", "province_segments", "statutory_holidays"]
