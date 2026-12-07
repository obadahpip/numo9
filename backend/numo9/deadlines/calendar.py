"""Business days and the weekend / holiday roll of deadlines (O-04-T03).

``BusinessDayCalendar(jurisdictions)`` — Saturdays, Sundays and the statutory holidays of the
given jurisdictions from the N-13 tables (``numo9.holidays``: ``FED`` and every province and
territory; the holiday's date **and** its observed day, platform days only — an organisation's
own extra days off never move a CRA due date), read once per jurisdiction and year:

- ``is_business_day(day)``; ``next_business_day`` / ``previous_business_day``;
- ``roll(day, method)`` → ``Rolled`` (the date, the nominal date, the days skipped with their
  reason — ``weekend`` or the holiday's name — and ``checked``: whether every year involved has a
  holiday calendar). A year without a calendar is never read as "no holidays": weekends still
  roll and ``checked`` is False, so the screens can say "holidays not checked".

``roll_due(deadline_type, day, province=…)`` applies the type's ``DeadlineRule`` (configurable
table, ``deadlines 0002`` seed: next business day; federal holidays for the CRA, federal and
Quebec for Revenu Québec; no roll for engagement and custom dates). A type without a row uses the
default (next business day, federal).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import DeadlineRule, RollMethod

FEDERAL = "FED"
ORG = "ORG"  # the organisation's own province
ONE_DAY = dt.timedelta(days=1)
MAX_ROLL = 31

DEFAULT_RULE: tuple[str, tuple[str, ...]] = (RollMethod.NEXT_BUSINESS_DAY, (FEDERAL,))


@dataclass(frozen=True)
class Skipped:
    day: dt.date
    reason: str  # "weekend" or the holiday's name


@dataclass(frozen=True)
class Rolled:
    date: dt.date
    nominal: dt.date
    skipped: tuple[Skipped, ...] = ()
    checked: bool = True

    @property
    def rolled(self) -> bool:
        return self.date != self.nominal

    def as_dict(self) -> dict[str, object]:
        return {
            "date": self.date.isoformat(),
            "nominal": self.nominal.isoformat(),
            "rolled": self.rolled,
            "skipped": [{"day": s.day.isoformat(), "reason": s.reason} for s in self.skipped],
            "holidays_checked": self.checked,
        }


@dataclass
class BusinessDayCalendar:
    jurisdictions: tuple[str, ...] = (FEDERAL,)
    _years: dict[tuple[str, int], dict[dt.date, str] | None] = field(default_factory=dict)

    def _holidays(self, place: str, year: int) -> dict[dt.date, str] | None:
        if (place, year) not in self._years:
            from numo9.holidays.models import StatHoliday, StatHolidayCalendar

            found = StatHolidayCalendar.objects.filter(jurisdiction=place, year=year).first()
            if found is None:
                self._years[(place, year)] = None
            else:
                days: dict[dt.date, str] = {}
                for date, observed, name in StatHoliday.objects.filter(calendar=found).values_list(
                    "date", "observed_on", "name"
                ):
                    days.setdefault(date, name)
                    days.setdefault(observed, name)
                self._years[(place, year)] = days
        return self._years[(place, year)]

    def holiday(self, day: dt.date) -> str | None:
        for place in self.jurisdictions:
            name = (self._holidays(place, day.year) or {}).get(day)
            if name:
                return name
        return None

    def checked(self, day: dt.date) -> bool:
        """Every jurisdiction has a holiday calendar for ``day``'s year."""
        return all(self._holidays(place, day.year) is not None for place in self.jurisdictions)

    def is_business_day(self, day: dt.date) -> bool:
        return day.weekday() < 5 and self.holiday(day) is None

    def _reason(self, day: dt.date) -> str:
        return "weekend" if day.weekday() >= 5 else (self.holiday(day) or "")

    def _walk(self, day: dt.date, step: dt.timedelta) -> tuple[dt.date, list[Skipped]]:
        skipped: list[Skipped] = []
        for _ in range(MAX_ROLL):
            if self.is_business_day(day):
                return day, skipped
            skipped.append(Skipped(day, self._reason(day)))
            day += step
        raise ValueError(f"No business day within {MAX_ROLL} days of {day.isoformat()}.")

    def next_business_day(self, day: dt.date) -> dt.date:
        return self._walk(day, ONE_DAY)[0]

    def previous_business_day(self, day: dt.date) -> dt.date:
        return self._walk(day, -ONE_DAY)[0]

    def roll(self, day: dt.date, method: str = RollMethod.NEXT_BUSINESS_DAY) -> Rolled:
        if method == RollMethod.NONE:
            return Rolled(day, day, (), True)
        step = -ONE_DAY if method == RollMethod.PREVIOUS_BUSINESS_DAY else ONE_DAY
        date, skipped = self._walk(day, step)
        return Rolled(date, day, tuple(skipped), self.checked(day) and self.checked(date))


def rules() -> dict[str, tuple[str, tuple[str, ...]]]:
    """Every type's (roll method, jurisdictions) from the ``DeadlineRule`` table."""
    return {
        row.deadline_type: (row.roll, tuple(row.jurisdictions or (FEDERAL,)))
        for row in DeadlineRule.objects.all()
    }


class Roller:
    """Rolls due dates by type with one cached calendar per set of jurisdictions (a generator
    run creates one; the rule table and the holiday years are read once)."""

    def __init__(self, province: str = "") -> None:
        self.province = province
        self._rules: dict[str, tuple[str, tuple[str, ...]]] | None = None
        self._calendars: dict[tuple[str, ...], BusinessDayCalendar] = {}

    def rule(self, deadline_type: str) -> tuple[str, tuple[str, ...]]:
        if self._rules is None:
            self._rules = rules()
        method, places = self._rules.get(deadline_type, DEFAULT_RULE)
        return method, self._resolve(places)

    def _resolve(self, places: Iterable[str]) -> tuple[str, ...]:
        out: list[str] = []
        for place in places:
            name = (self.province or "") if place == ORG else place
            if name and name not in out:
                out.append(name)
        return tuple(out) or (FEDERAL,)

    def calendar(self, jurisdictions: tuple[str, ...]) -> BusinessDayCalendar:
        if jurisdictions not in self._calendars:
            self._calendars[jurisdictions] = BusinessDayCalendar(jurisdictions)
        return self._calendars[jurisdictions]

    def roll(self, deadline_type: str, day: dt.date) -> Rolled:
        method, places = self.rule(deadline_type)
        return self.calendar(places).roll(day, method)


def roll_due(deadline_type: str, day: dt.date, *, province: str = "") -> Rolled:
    """``day`` rolled under ``deadline_type``'s rule (module docstring)."""
    return Roller(province).roll(deadline_type, day)
