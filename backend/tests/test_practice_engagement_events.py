"""O-02-T08 — task spawning seam: the queued domain event ``engagement.engaged``.

Acceptance: the event is emitted once per transition into ``engaged`` (outbox, keyed on the
transition) with the services' checklist items and due dates; in-process hooks (O-06) get it too;
other moves emit nothing.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.jobs.models import OutboxEvent
from numo9.practice import catalogue, events
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.events import on_transition
from numo9.practice.models import EngagementStatus, EngagementTransition
from numo9.practice.states import transition
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db
S = EngagementStatus


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    return EngagementWorld()


def _events(w: EngagementWorld) -> list[OutboxEvent]:
    with org_context(w.maple):
        return list(OutboxEvent.objects.filter(event_type="engagement.engaged"))


def test_engaged_is_emitted_once_per_transition(w: EngagementWorld) -> None:
    seen: list[dict[str, Any]] = []
    hook = lambda engagement, payload: seen.append(payload)  # noqa: E731
    events.ENGAGED_HOOKS.append(hook)
    try:
        engagement = create_engagement(
            w.firm,
            w.maple,
            user=w.sam,
            lines=[LineInput(w.bookkeeping)],
            period_start=dt.date(2026, 12, 1),
            owner_staff=w.sam_member,
        )
        assert _events(w) == []
        row = transition(engagement, S.ENGAGED, user=w.sam, reason="Paper letter signed")
        transition(engagement, S.IN_PROGRESS, user=w.sam)
        on_transition(engagement, row)  # a replay of the same transition: no second event
    finally:
        events.ENGAGED_HOOKS.remove(hook)
    stored = _events(w)
    assert len(stored) == 1
    payload = stored[0].payload
    assert stored[0].key == f"engagement.engaged:{row.public_id}"
    assert payload["number"] == "ENG-0001" and payload["owner"] == str(w.sam.public_id)
    assert [(d["key"], d["kind"], d["due_date"]) for d in payload["deliverables"]] == [
        ("statements", "document", None),
        ("reconcile", "task", "2026-12-11"),
    ]
    assert len(seen) == 2 and seen[0]["transition"] == str(row.public_id)  # hook ran per call
    assert (
        EngagementTransition.objects.for_practice(w.firm).filter(to_status=S.ENGAGED).count() == 1
    )
