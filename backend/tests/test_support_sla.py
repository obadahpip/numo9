"""T-05H-T08 — SLA timer service: acknowledge / workaround / resolve deadlines in Eastern-time
business days (09:00–17:00, Ontario holidays from the N-13 tables), at-risk and breached flags.
Cases include Friday 16:00 ET and holidays (Christmas / Boxing Day observed, Family Day)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.support.sla import AT_RISK, BREACHED, ET, MET, ON_TRACK, BusinessClock, timers
from tests.support_helpers import URL, report, reporter, reset_tracker

pytestmark = pytest.mark.django_db


def et(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(year, month, day, hour, minute, tzinfo=ET)


@pytest.fixture
def clock() -> BusinessClock:
    return BusinessClock()


@pytest.mark.parametrize(
    ("received", "due"),
    [
        # Friday 16:00 ET: 1 h on Friday + 7 h on Monday.
        (et(2026, 11, 6, 16), et(2026, 11, 9, 16)),
        # Friday 17:30 (after hours) and Saturday: the whole of Monday.
        (et(2026, 11, 6, 17, 30), et(2026, 11, 9, 17)),
        (et(2026, 11, 7, 11), et(2026, 11, 9, 17)),
        # Tuesday 07:00, before the day starts: 17:00 the same day.
        (et(2026, 11, 10, 7), et(2026, 11, 10, 17)),
        # Thursday 24 Dec 16:00: Christmas (Fri) and Boxing Day observed (Mon 28) are skipped.
        (et(2026, 12, 24, 16), et(2026, 12, 29, 16)),
        # Friday before Family Day 2027 (Mon 15 Feb): due Tuesday.
        (et(2027, 2, 12, 16), et(2027, 2, 16, 16)),
        # Wednesday 30 Dec 2026 10:00: due Thursday 10:00.
        (et(2026, 12, 30, 10), et(2026, 12, 31, 10)),
        # Thursday 31 Dec 12:00 → 5 h that day, New Year's Day skipped, 3 h on Monday 4 Jan.
        (et(2026, 12, 31, 12), et(2027, 1, 4, 12)),
    ],
)
def test_one_business_day_acknowledgement(
    clock: BusinessClock, received: dt.datetime, due: dt.datetime
) -> None:
    for severity in ("sev-2", "sev-3", "sev-4"):
        assert timers(severity, received, clock=clock).acknowledge_by == due


def test_dst_change_keeps_local_hours(clock: BusinessClock) -> None:
    # Friday 30 Oct 2026 16:00 EDT → Monday 2 Nov 16:00 EST (clocks went back on 1 Nov).
    due = timers("sev-3", et(2026, 10, 30, 16), clock=clock).acknowledge_by
    assert due == et(2026, 11, 2, 16) and due.utcoffset() == dt.timedelta(hours=-5)


def test_sev1_overlap_and_after_hours(clock: BusinessClock) -> None:
    # In the overlap window (08:00–12:00 ET, business day): 1 h.
    found = timers("sev-1", et(2026, 11, 10, 9, 30), clock=clock)
    assert found.acknowledge_by == et(2026, 11, 10, 10, 30)
    assert found.get("workaround").due == et(2026, 11, 10, 17, 30)  # type: ignore[union-attr]
    assert found.resolve_by == et(2026, 11, 12, 9, 30)  # 2 business days
    # Friday 16:00 ET: outside the overlap → 4 h wall-clock (on-call), 20:00 Friday.
    friday = timers("sev-1", et(2026, 11, 6, 16), clock=clock)
    assert friday.acknowledge_by == et(2026, 11, 6, 20)
    assert friday.resolve_by == et(2026, 11, 10, 16)
    # On a holiday morning (Christmas, 10:00) the overlap doesn't apply: 4 h.
    assert timers("sev-1", et(2026, 12, 25, 10), clock=clock).acknowledge_by == et(2026, 12, 25, 14)


def test_sev1_never_later_than_one_business_day(clock: BusinessClock) -> None:
    # 16:30 on a business day: 4 h wall-clock = 20:30, one business day = next day 16:30 → 20:30.
    assert timers("sev-1", et(2026, 11, 10, 16, 30), clock=clock).acknowledge_by == et(
        2026, 11, 10, 20, 30
    )
    # One business day is never shorter than 4 wall-clock hours, so the cap holds by itself.
    received = et(2026, 11, 13, 16, 59)
    assert timers("sev-1", received, clock=clock).acknowledge_by <= clock.add(received, 8)


def test_resolve_targets(clock: BusinessClock) -> None:
    assert timers("sev-2", et(2026, 11, 6, 16), clock=clock).resolve_by == et(2026, 11, 13, 16)
    assert timers("sev-3", et(2026, 11, 6, 16), clock=clock).resolve_by is None
    assert timers("sev-4", et(2026, 11, 6, 16), clock=clock).resolve_by is None


def test_states(clock: BusinessClock) -> None:
    received = et(2026, 11, 6, 16)  # due Monday 16:00 (8 business hours)
    found = timers("sev-3", received, clock=clock)
    ack = found.get("acknowledge")
    assert ack is not None
    assert ack.state(et(2026, 11, 9, 9), clock) == ON_TRACK  # 7 h left
    assert ack.state(et(2026, 11, 9, 14), clock) == AT_RISK  # 2 h left = 25 %
    assert ack.state(et(2026, 11, 9, 16, 1), clock) == BREACHED
    assert ack.remaining_hours(et(2026, 11, 9, 14), clock) == 2.0
    # Weekend time does not count: Saturday noon still has 7 business hours left.
    assert ack.state(et(2026, 11, 7, 12), clock) == ON_TRACK
    met = timers("sev-3", received, acknowledged_at=et(2026, 11, 9, 10), clock=clock)
    assert met.overall(et(2026, 11, 20), clock) == MET
    late = timers("sev-3", received, acknowledged_at=et(2026, 11, 9, 16, 30), clock=clock)
    assert late.overall(et(2026, 11, 20), clock) == BREACHED
    # Overall = the worst open clock: Sev-2 acknowledged in time, resolve overdue.
    two = timers("sev-2", received, acknowledged_at=et(2026, 11, 9, 10), clock=clock)
    assert two.states(et(2026, 11, 13, 16, 30), clock) == {"acknowledge": MET, "resolve": BREACHED}
    assert two.overall(et(2026, 11, 13, 16, 30), clock) == BREACHED


def test_year_without_holiday_calendar_is_flagged(clock: BusinessClock) -> None:
    found = timers("sev-3", et(2031, 1, 6, 10), clock=clock)
    assert found.acknowledge_by == et(2031, 1, 7, 10)
    assert found.holidays_checked is False
    assert timers("sev-3", et(2026, 11, 6, 16), clock=clock).holidays_checked is True


def test_business_hours_between(clock: BusinessClock) -> None:
    assert clock.between(et(2026, 11, 6, 16), et(2026, 11, 9, 16)) == 8
    assert clock.between(et(2026, 11, 9, 16), et(2026, 11, 6, 16)) == -8
    assert clock.between(et(2026, 12, 24, 9), et(2026, 12, 29, 9)) == 8  # 24th only


def test_api_returns_the_acknowledgement_deadline(settings: Any) -> None:
    reset_tracker()
    browser, _, organisation = reporter()
    body = report(browser, organisation).json()
    assert body["acknowledge_by"]
    [listed] = browser.get(URL).json()["requests"]
    assert listed["acknowledge_by"] == body["acknowledge_by"]
