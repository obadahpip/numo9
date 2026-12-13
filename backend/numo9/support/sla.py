"""SLA timer service (T-05H-T08): acknowledge / workaround / resolve deadlines of a ticket in
Eastern-time business days, and whether each is on track, at risk, breached or met.

**Clock** (docs/runbook/hypercare.md#hours): business hours are 09:00–17:00 America/Toronto,
Monday to Friday, except Ontario statutory holidays and their observed days (the N-13 tables
through ``deadlines.calendar.BusinessDayCalendar(("ON",))``). One business day = 8 business
hours. Time outside business hours does not count: a ticket received Friday 16:00 ET with one
business day to acknowledge is due Monday 16:00 ET; received on a Saturday it is due Monday
17:00. A year without a holiday calendar counts weekends only and is flagged
(``holidays_checked`` False) — never read as "no holidays".

**Targets** (hypercare severity matrix):

- Sev-1 — acknowledge in 1 h if received in the overlap window (08:00–12:00 ET on a business
  day), else 4 h, wall-clock (on-call), never later than 1 business day; workaround 8 h
  wall-clock; resolve in 2 business days;
- Sev-2 — acknowledge in 1 business day; resolve in 5 business days;
- Sev-3 / Sev-4 — acknowledge in 1 business day; resolution is the next scheduled release /
  the backlog (no clock).

**States** per clock at ``now``: ``met`` (done by the deadline), ``breached`` (done late, or not
done and past due), ``at_risk`` (not done, 25 % or less of the allowed time left — business
hours for business clocks), else ``on_track``. A ticket's overall state is the worst open one
(breached > at risk > on track), ``met`` when every clock is met.

The acknowledge clock stops at ``acknowledged_at``; workaround and resolve clocks stop at
``resolved_at`` (fix released or closed).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any
from zoneinfo import ZoneInfo

from django.utils import timezone

from numo9.deadlines.calendar import BusinessDayCalendar

ET = ZoneInfo("America/Toronto")
DAY_START = dt.time(9)
DAY_END = dt.time(17)
HOURS_PER_DAY = 8
OVERLAP = (dt.time(8), dt.time(12))
AT_RISK_SHARE = 0.25

ON_TRACK, AT_RISK, BREACHED, MET = "on_track", "at_risk", "breached", "met"
_RANK = {MET: 0, ON_TRACK: 1, AT_RISK: 2, BREACHED: 3}


@dataclass
class BusinessClock:
    """Business-hour arithmetic in ET over the Ontario holiday calendar."""

    calendar: BusinessDayCalendar = field(default_factory=lambda: BusinessDayCalendar(("ON",)))

    def is_business_day(self, day: dt.date) -> bool:
        return self.calendar.is_business_day(day)

    def checked(self, *moments: dt.datetime) -> bool:
        return all(self.calendar.checked(m.astimezone(ET).date()) for m in moments)

    def _day_window(self, day: dt.date) -> tuple[dt.datetime, dt.datetime]:
        return (
            dt.datetime.combine(day, DAY_START, tzinfo=ET),
            dt.datetime.combine(day, DAY_END, tzinfo=ET),
        )

    def add(self, start: dt.datetime, hours: float) -> dt.datetime:
        """``start`` plus ``hours`` business hours."""
        left = dt.timedelta(hours=hours)
        local = start.astimezone(ET)
        day = local.date()
        for _ in range(400):
            if self.is_business_day(day):
                opens, closes = self._day_window(day)
                begin = max(local, opens)
                if begin < closes:
                    available = closes - begin
                    if left <= available:
                        return begin + left
                    left -= available
            day += dt.timedelta(days=1)
            local = dt.datetime.combine(day, dt.time(0), tzinfo=ET)
        raise ValueError("No business time found within 400 days.")

    def between(self, start: dt.datetime, end: dt.datetime) -> float:
        """Business hours from ``start`` to ``end`` (negative when ``end`` is earlier)."""
        if end < start:
            return -self.between(end, start)
        total = dt.timedelta()
        day = start.astimezone(ET).date()
        last = end.astimezone(ET).date()
        while day <= last:
            if self.is_business_day(day):
                opens, closes = self._day_window(day)
                lo, hi = max(start, opens), min(end, closes)
                if hi > lo:
                    total += hi - lo
            day += dt.timedelta(days=1)
        return total.total_seconds() / 3600

    def in_overlap(self, moment: dt.datetime) -> bool:
        local = moment.astimezone(ET)
        return self.is_business_day(local.date()) and OVERLAP[0] <= local.time() < OVERLAP[1]


@dataclass(frozen=True)
class Clock:
    name: str  # "acknowledge", "workaround", "resolve"
    due: dt.datetime
    allowed: float  # hours in the clock's own unit
    business: bool  # business hours (True) or wall-clock hours
    stopped_at: dt.datetime | None

    def state(self, now: dt.datetime, clock: BusinessClock) -> str:
        if self.stopped_at is not None:
            return MET if self.stopped_at <= self.due else BREACHED
        if now > self.due:
            return BREACHED
        left = (
            clock.between(now, self.due)
            if self.business
            else (self.due - now).total_seconds() / 3600
        )
        return AT_RISK if left <= self.allowed * AT_RISK_SHARE else ON_TRACK

    def remaining_hours(self, now: dt.datetime, clock: BusinessClock) -> float:
        if self.business:
            return round(clock.between(now, self.due), 2)
        return round((self.due - now).total_seconds() / 3600, 2)


@dataclass(frozen=True)
class Timers:
    clocks: tuple[Clock, ...]
    holidays_checked: bool

    def get(self, name: str) -> Clock | None:
        return next((c for c in self.clocks if c.name == name), None)

    @property
    def acknowledge_by(self) -> dt.datetime:
        return self.clocks[0].due  # the acknowledge clock comes first for every severity

    @property
    def resolve_by(self) -> dt.datetime | None:
        found = self.get("resolve")
        return found.due if found else None

    def states(self, now: dt.datetime, clock: BusinessClock) -> dict[str, str]:
        return {c.name: c.state(now, clock) for c in self.clocks}

    def overall(self, now: dt.datetime, clock: BusinessClock) -> str:
        states = list(self.states(now, clock).values())
        if all(s == MET for s in states):
            return MET
        open_or_late = [s for s in states if s != MET]
        return max(open_or_late, key=lambda s: _RANK[s])


def timers(
    severity: str,
    reported_at: dt.datetime,
    *,
    acknowledged_at: dt.datetime | None = None,
    resolved_at: dt.datetime | None = None,
    clock: BusinessClock | None = None,
) -> Timers:
    clock = clock or BusinessClock()
    one_day = clock.add(reported_at, HOURS_PER_DAY)
    clocks: list[Clock] = []
    if severity == "sev-1":
        wall = 1 if clock.in_overlap(reported_at) else 4
        ack = min(reported_at + dt.timedelta(hours=wall), one_day)
        clocks.append(Clock("acknowledge", ack, wall, False, acknowledged_at))
        clocks.append(
            Clock("workaround", reported_at + dt.timedelta(hours=8), 8, False, resolved_at)
        )
        clocks.append(
            Clock("resolve", clock.add(reported_at, 2 * HOURS_PER_DAY), 16, True, resolved_at)
        )
    else:
        clocks.append(Clock("acknowledge", one_day, HOURS_PER_DAY, True, acknowledged_at))
        if severity == "sev-2":
            clocks.append(
                Clock("resolve", clock.add(reported_at, 5 * HOURS_PER_DAY), 40, True, resolved_at)
            )
    checked = clock.checked(reported_at, *(c.due for c in clocks))
    return Timers(tuple(clocks), checked)


def for_request(item: Any, clock: BusinessClock | None = None) -> Timers:
    return timers(
        item.severity,
        item.reported_at,
        acknowledged_at=item.acknowledged_at,
        resolved_at=item.resolved_at,
        clock=clock,
    )


def summary(
    item: Any, now: dt.datetime | None = None, clock: BusinessClock | None = None
) -> dict[str, Any]:
    """The timers of a request as the APIs show them."""
    clock = clock or BusinessClock()
    moment = now or timezone.now()
    found = for_request(item, clock)
    return {
        "acknowledge_by": found.acknowledge_by,
        "resolve_by": found.resolve_by,
        "workaround_by": (w.due if (w := found.get("workaround")) else None),
        "state": found.overall(moment, clock),
        "clocks": {
            c.name: {
                "due": c.due,
                "state": c.state(moment, clock),
                "remaining_hours": None if c.stopped_at else c.remaining_hours(moment, clock),
                "business_hours": c.business,
            }
            for c in found.clocks
        },
        "holidays_checked": found.holidays_checked,
    }
