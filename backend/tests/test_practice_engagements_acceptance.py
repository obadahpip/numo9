"""O-02-T18 — the engagement tests the card names, gathered: state-machine matrix, signature
evidence, recurring idempotency, assignment revocation.

The full matrices live in their task files (``test_practice_engagement_states.py`` — 64 pairs and
the guards; ``test_practice_esign.py`` / ``test_practice_signature_flow.py``;
``test_practice_recurring_engagements.py``); this file checks the deliverable acceptance end to
end: every transition audited (actor, time, reason) in the activity and the audit log; a signed
letter stored with its evidence; billing once only; and the edge case "the organisation loses the
practice assignment mid-engagement — read-only for the removed staff, visible to the remaining".
"""

from __future__ import annotations

import datetime as dt
import itertools

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.ledger.template import load_template
from numo9.practice import catalogue
from numo9.practice.billing import bill
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import EngagementLetter, EngagementStatus, EngagementTransition
from numo9.practice.recurring import generate_due
from numo9.practice.signature_flow import send_for_signature, sign
from numo9.practice.states import ALLOWED, transition
from numo9.tenancy.models import PracticeAssignment
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db
S = EngagementStatus
API = "/api/v1/practice/engagements"


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    world = EngagementWorld()
    load_template(world.books, "ON")
    return world


def _browser(person: object) -> Client:
    browser = Client()
    browser.force_login(person)  # type: ignore[arg-type]
    return browser


def test_matrix_shape() -> None:
    pairs = list(itertools.product(S.values, S.values))
    allowed = [(a, b) for a, b in pairs if b in ALLOWED[a]]
    assert len(pairs) == 64 and len(allowed) == 17
    assert ALLOWED[S.CANCELLED] == frozenset()


def test_lifecycle_audited_signed_with_evidence_billed_once(w: EngagementWorld) -> None:
    engagement = create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    letter = send_for_signature(engagement, user=w.sam)
    sign(letter, user=w.ana, ip="198.51.100.4", user_agent="Safari", consent=True)
    for status in (S.IN_PROGRESS, S.IN_REVIEW, S.COMPLETED):
        transition(engagement, status, user=w.sam)
    bill(engagement, user=w.admin_user)
    rows = list(EngagementTransition.objects.for_practice(w.firm).filter(engagement=engagement))
    assert [r.to_status for r in rows] == [
        S.PROPOSED,
        S.AWAITING_SIGNATURE,
        S.ENGAGED,
        S.IN_PROGRESS,
        S.IN_REVIEW,
        S.COMPLETED,
        S.BILLED,
    ]
    assert all(r.created_at and r.actor_label for r in rows)
    status_events = AuditEvent.platform_events.filter(
        object_type="practice.Engagement", object_id=str(engagement.public_id)
    )
    assert status_events.filter(action="practice.engagement.updated").count() >= 6
    stored = EngagementLetter._base_manager.get(pk=letter.pk)
    assert (stored.signer_ip, stored.signer_user_agent, len(stored.sha256)) == (
        "198.51.100.4",
        "Safari",
        64,
    )
    assert stored.certificate_id is not None
    with pytest.raises(Exception):  # noqa: B017 — billing a second time is refused
        bill(engagement, user=w.admin_user)


def test_recurring_twice_is_one(w: EngagementWorld) -> None:
    create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.bookkeeping)], recurs=True)
    assert generate_due(dt.date(2026, 12, 6))["created"] == 1
    assert generate_due(dt.date(2026, 12, 6))["created"] == 0


def test_assignment_revoked_mid_engagement(w: EngagementWorld) -> None:
    sam = _browser(w.sam)
    created = sam.post(
        API,
        {
            "practice": str(w.firm.public_id),
            "organisation": str(w.maple.public_id),
            "lines": [{"service": str(w.year_end.public_id)}],
            "owner": str(w.sam.public_id),
        },
        content_type="application/json",
    ).json()
    eid = created["id"]
    assignment = PracticeAssignment.objects.get(practice=w.firm, organisation=w.maple)
    assignment.assigned_staff.remove(w.sam_member)
    assignment.assigned_staff.add(w.kim_member)
    # Removed staff: their engagement stays readable, read-only; no change, no listing.
    seen = sam.get(f"{API}/{eid}")
    assert seen.status_code == 200 and seen.json()["read_only"] is True
    moved = sam.post(
        f"{API}/{eid}/transition", {"to": "engaged", "reason": "x"}, content_type="application/json"
    )
    assert moved.status_code == 404
    assert sam.get(f"{API}?practice={w.firm.public_id}").json()["count"] == 0
    # The remaining staff see and work on it normally.
    kim = _browser(w.kim)
    assert kim.get(f"{API}/{eid}").json()["read_only"] is False
    ok = kim.post(
        f"{API}/{eid}/transition",
        {"to": "engaged", "reason": "Paper letter"},
        content_type="application/json",
    )
    assert ok.status_code == 200
    # The whole assignment switched off: nobody works on a client the practice no longer serves;
    # the engagement's owner keeps it read-only.
    assignment.active = False
    assignment.save()
    assert kim.get(f"{API}/{eid}").status_code == 404
    assert sam.get(f"{API}/{eid}").json()["read_only"] is True
