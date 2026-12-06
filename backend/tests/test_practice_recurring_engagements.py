"""O-02-T09 — recurring engagement generator (beat job), idempotent per org:service:period.

Acceptance: two workers → one engagement per period. Sequential re-runs create nothing; a worker
that loses the race (its "exists?" check passed, the other inserted first) hits the unique key in
its savepoint and creates nothing either — exactly one engagement for the period remains.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.practice import catalogue, recurring
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import Engagement, EngagementLine
from numo9.practice.recurring import generate_due, period_of
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: D(2026, 12, 6))
    return EngagementWorld()


def test_periods() -> None:
    assert period_of("monthly", D(2027, 2, 14)) == (D(2027, 2, 1), D(2027, 2, 28))
    assert period_of("quarterly", D(2026, 11, 30)) == (D(2026, 10, 1), D(2026, 12, 31))
    assert period_of("annual", D(2026, 6, 1)) == (D(2026, 1, 1), D(2026, 12, 31))


def _plan(w: EngagementWorld) -> Engagement:
    return create_engagement(
        w.firm,
        w.maple,
        user=w.sam,
        lines=[LineInput(w.bookkeeping), LineInput(w.year_end)],  # one-off line is ignored
        recurs=True,
        owner_staff=w.sam_member,
    )


def test_one_engagement_per_period_and_reruns_create_nothing(w: EngagementWorld) -> None:
    plan = _plan(w)
    catalogue.schedule_price(w.bookkeeping, "375.00", D(2027, 1, 1))
    assert generate_due(D(2026, 12, 6))["created"] == 1
    assert generate_due(D(2026, 12, 20))["created"] == 0  # same month
    assert generate_due(D(2027, 1, 3))["created"] == 1
    made = list(Engagement.objects.for_practice(w.firm).filter(recurring_parent=plan))
    assert [(e.period_start, e.period_end, e.owner_staff) for e in made] == [
        (D(2027, 1, 1), D(2027, 1, 31), w.sam_member),
        (D(2026, 12, 1), D(2026, 12, 31), w.sam_member),
    ]
    prices = {
        e.period_start: EngagementLine.objects.for_practice(w.firm).get(engagement=e).unit_price
        for e in made
    }
    assert prices == {D(2026, 12, 1): Decimal("350.00"), D(2027, 1, 1): Decimal("375.00")}
    assert made[1].recurrence_key == f"{w.maple.public_id}:{w.bookkeeping.public_id}:2026-12-01"


def test_a_worker_losing_the_race_creates_nothing(
    w: EngagementWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _plan(w)
    assert generate_due(D(2026, 12, 6))["created"] == 1  # worker A
    monkeypatch.setattr(recurring, "_exists", lambda practice_id, key: False)  # B checked first
    assert generate_due(D(2026, 12, 6))["created"] == 0  # B's insert hits the unique key
    assert Engagement.objects.for_practice(w.firm).filter(recurring_parent=plan).count() == 1


def test_cancelled_plans_are_skipped(w: EngagementWorld) -> None:
    from numo9.practice.states import transition

    plan = _plan(w)
    transition(plan, "cancelled", user=w.sam, reason="Client left")
    assert generate_due(D(2026, 12, 6)) == {"plans": 0, "created": 0}
