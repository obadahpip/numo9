"""O-02-T03 — ``EngagementTransition`` (append-only) + the state machine.

Acceptance: a disallowed transition raises ``InvalidTransition``; every transition writes its row.
Parameterised over all 64 (from, to) pairs with each move's flow given (signature, billing) and a
reason, so only the table decides; then each guard on its own; the table can't be edited in the
database; hooks run once per move.
"""

from __future__ import annotations

import datetime as dt
import itertools
from typing import Any

import pytest
from django.db import InternalError, ProgrammingError, transaction

from numo9.practice import catalogue, states
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import Engagement, EngagementStatus, EngagementTransition
from numo9.practice.states import ALLOWED, InvalidTransition, transition
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db

S = EngagementStatus
ALL = list(S.values)


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    return EngagementWorld()


def _engagement(w: EngagementWorld, status: str = S.PROPOSED) -> Engagement:
    engagement = create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    if status != S.PROPOSED:
        Engagement._base_manager.filter(pk=engagement.pk).update(
            status=status, cancelled_reason="x" if status == S.CANCELLED else ""
        )
        engagement.refresh_from_db()
    return engagement


def _via(current: str, to: str) -> str:
    if to == S.AWAITING_SIGNATURE or (current == S.AWAITING_SIGNATURE and to != S.CANCELLED):
        return "signature"
    return "billing" if to == S.BILLED else ""


@pytest.mark.parametrize(("current", "to"), list(itertools.product(ALL, ALL)))
def test_every_pair_follows_the_table(w: EngagementWorld, current: str, to: str) -> None:
    engagement = _engagement(w, current)
    before = EngagementTransition.objects.for_practice(w.firm).filter(engagement=engagement).count()
    kwargs = {
        "user": w.sam,
        "reason": "because",
        "via": _via(current, to),
        "meta": {"credit_note": "issue"},
    }
    if to in ALLOWED[current]:
        row = transition(engagement, to, **kwargs)  # type: ignore[arg-type]
        engagement.refresh_from_db()
        assert engagement.status == to
        assert (row.from_status, row.to_status, row.reason) == (current, to, "because")
        assert row.created_by == w.sam and "Sam Patel" in row.actor_label
        after = EngagementTransition.objects.for_practice(w.firm).filter(engagement=engagement)
        assert after.count() == before + 1
    else:
        with pytest.raises(InvalidTransition) as refused:
            transition(engagement, to, **kwargs)  # type: ignore[arg-type]
        assert refused.value.code == "practice.engagement.invalid_transition"
        assert refused.value.allowed == sorted(ALLOWED[current])
        engagement.refresh_from_db()
        assert engagement.status == current
        after = EngagementTransition.objects.for_practice(w.firm).filter(engagement=engagement)
        assert after.count() == before


@pytest.mark.parametrize(
    ("current", "to", "kwargs", "code"),
    [
        (S.PROPOSED, S.AWAITING_SIGNATURE, {}, "practice.engagement.signature_flow"),
        (S.AWAITING_SIGNATURE, S.ENGAGED, {"reason": "x"}, "practice.engagement.signature_flow"),
        (S.AWAITING_SIGNATURE, S.PROPOSED, {"reason": "x"}, "practice.engagement.signature_flow"),
        (S.PROPOSED, S.ENGAGED, {}, "practice.engagement.reason_required"),
        (S.IN_REVIEW, S.IN_PROGRESS, {}, "practice.engagement.reason_required"),
        (S.COMPLETED, S.IN_REVIEW, {}, "practice.engagement.reason_required"),
        (S.COMPLETED, S.BILLED, {"reason": "x"}, "practice.engagement.billing_flow"),
        (S.ENGAGED, S.CANCELLED, {}, "practice.engagement.reason_required"),
        (S.BILLED, S.CANCELLED, {"reason": "x"}, "practice.engagement.credit_note_decision"),
    ],
)
def test_guards(
    w: EngagementWorld, current: str, to: str, kwargs: dict[str, Any], code: str
) -> None:
    engagement = _engagement(w, current)
    with pytest.raises(InvalidTransition) as refused:
        transition(engagement, to, user=w.sam, **kwargs)
    assert refused.value.code == code


def test_creation_and_cancellation_are_recorded(w: EngagementWorld) -> None:
    engagement = _engagement(w)
    transition(engagement, S.ENGAGED, user=w.sam, reason="Signed on paper")
    transition(engagement, S.CANCELLED, user=w.sam, reason="Client sold the business")
    engagement.refresh_from_db()
    assert engagement.cancelled_reason == "Client sold the business"
    rows = EngagementTransition.objects.for_practice(w.firm).filter(engagement=engagement)
    assert [(r.from_status, r.to_status, r.via) for r in rows] == [
        ("", S.PROPOSED, "created"),
        (S.PROPOSED, S.ENGAGED, ""),
        (S.ENGAGED, S.CANCELLED, ""),
    ]


def test_transitions_are_append_only(w: EngagementWorld) -> None:
    engagement = _engagement(w)
    row = EngagementTransition.objects.for_practice(w.firm).get(engagement=engagement)
    for statement in (
        lambda: EngagementTransition._base_manager.filter(pk=row.pk).update(reason="edited"),
        lambda: EngagementTransition._base_manager.filter(pk=row.pk).delete(),
    ):
        with transaction.atomic(), pytest.raises((InternalError, ProgrammingError)):
            statement()


def test_hooks_run_once_per_move(w: EngagementWorld) -> None:
    seen: list[tuple[str, str]] = []
    hook = lambda engagement, row: seen.append((row.from_status, row.to_status))  # noqa: E731
    states.TRANSITION_HOOKS.append(hook)
    try:
        engagement = _engagement(w)
        transition(engagement, S.ENGAGED, user=w.sam, reason="Paper letter")
        transition(engagement, S.IN_PROGRESS, user=w.sam)
    finally:
        states.TRANSITION_HOOKS.remove(hook)
    assert seen == [(S.PROPOSED, S.ENGAGED), (S.ENGAGED, S.IN_PROGRESS)]
