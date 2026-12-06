"""Reading the statutory holiday calendar (N-13-T02) — the one entry point for every module.

Callers: leave working days (M-03-T08), pay periods and stat-holiday pay (N-02-T03, N-13-T04 …),
remittance due-date business-day adjustment (N-07-T04).

- ``holidays_in_year(jurisdiction, year, organisation)`` — the platform calendar of that year with
  the organisation's own changes applied (added days in, hidden days out), by date;
- ``holidays_between(start, end, jurisdiction, organisation)`` — the holidays whose date **or**
  observed day falls between ``start`` and ``end`` (both inclusive);
- ``is_stat_holiday(day, jurisdiction, organisation)`` — ``day`` is a holiday or the observed day
  off of one (Sat 2026-12-26 Boxing Day and Mon 2026-12-28 are both true in Ontario);
- ``days_off_between`` — the set of those days; ``working_days_between`` — the days of the work
  week (Monday–Friday by default) that are not days off: a Monday–Friday request over Victoria
  Day (Ontario, 2026-05-18 … 22) counts 4.

``organisation`` defaults to the active organisation (``current_org()``); with none, only the
platform calendar is used. A year with no calendar raises ``HolidayCalendarMissing`` — a missing
year is never read as "no holidays" (wireframe N-13.1, marker 9).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from django.utils.translation import gettext as _

from numo9.tenancy.context import current_org, org_context

from .models import OrgHolidayAction, OrgStatHoliday, StatHoliday, StatHolidayCalendar

if TYPE_CHECKING:
    from numo9.tenancy.models import Organisation

MONDAY_TO_FRIDAY: frozenset[int] = frozenset(range(5))


class HolidayCalendarMissing(LookupError):
    """No statutory holiday calendar for a jurisdiction and year (stable code
    ``holidays.calendar_missing``)."""

    code = "holidays.calendar_missing"

    def __init__(self, jurisdiction: str, year: int) -> None:
        self.jurisdiction, self.year = jurisdiction, year
        super().__init__(
            _("There is no %(year)s statutory holiday calendar for %(jurisdiction)s yet.")
            % {"year": year, "jurisdiction": jurisdiction}
        )


@dataclass(frozen=True, slots=True)
class Holiday:
    jurisdiction: str
    code: str
    name: str
    name_fr: str
    date: dt.date
    observed_on: dt.date
    origin: Literal["platform", "organisation"]

    @property
    def days_off(self) -> frozenset[dt.date]:
        """The holiday's date and its observed day (one day when they are the same)."""
        return frozenset({self.date, self.observed_on})

    def label(self, language: str = "en") -> str:
        return self.name_fr if language.lower().startswith("fr") and self.name_fr else self.name


def _organisation(organisation: Organisation | None) -> Organisation | None:
    return organisation if organisation is not None else current_org()


def holidays_in_year(
    jurisdiction: str, year: int, organisation: Organisation | None = None
) -> list[Holiday]:
    calendar = StatHolidayCalendar.objects.filter(jurisdiction=jurisdiction, year=year).first()
    if calendar is None:
        raise HolidayCalendarMissing(jurisdiction, year)
    days = {
        h.date: Holiday(jurisdiction, h.code, h.name, h.name_fr, h.date, h.observed_on, "platform")
        for h in StatHoliday.objects.filter(calendar=calendar)
    }
    org = _organisation(organisation)
    if org is not None:
        with org_context(org):
            changes = list(
                OrgStatHoliday.objects.filter(
                    jurisdiction=jurisdiction, date__year=year, deleted_at__isnull=True
                ).order_by("action", "date")
            )
        for change in changes:
            if change.action == OrgHolidayAction.HIDE:
                days.pop(change.date, None)
        for change in changes:
            if change.action == OrgHolidayAction.ADD:
                days[change.date] = Holiday(
                    jurisdiction,
                    change.code,
                    change.name,
                    change.name_fr,
                    change.date,
                    change.observed_on or change.date,
                    "organisation",
                )
    return [days[day] for day in sorted(days)]


def holidays_between(
    start: dt.date, end: dt.date, jurisdiction: str, organisation: Organisation | None = None
) -> list[Holiday]:
    """Holidays whose date or observed day is in ``start`` … ``end`` (inclusive), by date.

    The year before ``start`` is read too when its calendar exists (a late-December holiday
    observed in January); every year from ``start`` to ``end`` must have a calendar."""
    if end < start:
        return []
    result: list[Holiday] = []
    previous = start.year - 1
    if StatHolidayCalendar.objects.filter(jurisdiction=jurisdiction, year=previous).exists():
        result += holidays_in_year(jurisdiction, previous, organisation)
    for year in range(start.year, end.year + 1):
        result += holidays_in_year(jurisdiction, year, organisation)
    return [h for h in result if any(start <= day <= end for day in h.days_off)]


def days_off_between(
    start: dt.date, end: dt.date, jurisdiction: str, organisation: Organisation | None = None
) -> set[dt.date]:
    """Every holiday date and observed day off in ``start`` … ``end``."""
    return {
        day
        for h in holidays_between(start, end, jurisdiction, organisation)
        for day in h.days_off
        if start <= day <= end
    }


def is_stat_holiday(
    day: dt.date, jurisdiction: str, organisation: Organisation | None = None
) -> bool:
    return day in days_off_between(day, day, jurisdiction, organisation)


def working_days_between(
    start: dt.date,
    end: dt.date,
    jurisdiction: str,
    organisation: Organisation | None = None,
    work_week: Iterable[int] = MONDAY_TO_FRIDAY,
) -> int:
    """Days of ``work_week`` (``date.weekday()`` numbers) in ``start`` … ``end`` that are not a
    statutory holiday or observed day off."""
    if end < start:
        return 0
    week = frozenset(work_week)
    off = days_off_between(start, end, jurisdiction, organisation)
    count, day = 0, start
    while day <= end:
        if day.weekday() in week and day not in off:
            count += 1
        day += dt.timedelta(days=1)
    return count
