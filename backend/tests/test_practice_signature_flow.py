"""O-02-T07 — signature flow: send for signature → portal task → the owner signs → engaged.

Acceptance: a signed letter is immutable; a new version requires a new signature (re-issuing
invalidates the pending signature). Also: only an Owner signs, consent required, withdraw.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError

from numo9.practice import catalogue
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import (
    Engagement,
    EngagementStatus,
    EngagementTransition,
    LetterStatus,
    SignedLetterImmutable,
)
from numo9.practice.signature_flow import pending_signatures, send_for_signature, sign, withdraw
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db
S = EngagementStatus


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    return EngagementWorld()


def _engagement(w: EngagementWorld) -> Engagement:
    return create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])


def test_send_sign_engaged(w: EngagementWorld) -> None:
    engagement = _engagement(w)
    letter = send_for_signature(engagement, user=w.sam)
    engagement.refresh_from_db()
    assert engagement.status == S.AWAITING_SIGNATURE
    assert list(pending_signatures(w.maple)) == [letter]  # the portal task
    sign(letter, user=w.ana, ip="203.0.113.7", user_agent="Firefox", consent=True)
    engagement.refresh_from_db()
    letter.refresh_from_db()
    assert engagement.status == S.ENGAGED and letter.status == LetterStatus.SIGNED
    assert not pending_signatures(w.maple).exists()
    rows = EngagementTransition.objects.for_practice(w.firm).filter(engagement=engagement)
    assert [(r.to_status, r.via) for r in rows] == [
        (S.PROPOSED, "created"),
        (S.AWAITING_SIGNATURE, "signature"),
        (S.ENGAGED, "signature"),
    ]
    assert rows.last().created_by == w.ana  # type: ignore[union-attr]
    letter.text = "edited"
    with pytest.raises(SignedLetterImmutable):
        letter.save()
    with pytest.raises(ValidationError) as again:
        send_for_signature(engagement, user=w.sam)  # engaged: no new letter to sign here
    assert again.value.code == "practice.signature.not_sendable"


def test_reissue_invalidates_the_pending_signature(w: EngagementWorld) -> None:
    engagement = _engagement(w)
    first = send_for_signature(engagement, user=w.sam)
    second = send_for_signature(engagement, user=w.sam)
    first.refresh_from_db()
    assert (first.status, second.status, second.version) == (
        LetterStatus.WITHDRAWN,
        LetterStatus.SENT,
        2,
    )
    with pytest.raises(ValidationError) as stale:
        sign(first, user=w.ana, consent=True)
    assert stale.value.code == "practice.signature.not_pending"
    sign(second, user=w.ana, consent=True)
    engagement.refresh_from_db()
    assert engagement.status == S.ENGAGED


def test_only_an_owner_signs_and_consent_is_required(w: EngagementWorld) -> None:
    engagement = _engagement(w)
    letter = send_for_signature(engagement, user=w.sam)
    for person, consent, code in (
        (w.clerk, True, "practice.signature.not_owner"),
        (w.sam, True, "practice.signature.not_owner"),
        (w.ana, False, "practice.signature.consent"),
    ):
        with pytest.raises(ValidationError) as refused:
            sign(letter, user=person, consent=consent)
        assert refused.value.code == code
    engagement.refresh_from_db()
    assert engagement.status == S.AWAITING_SIGNATURE


def test_withdraw_returns_to_proposed(w: EngagementWorld) -> None:
    engagement = _engagement(w)
    letter = send_for_signature(engagement, user=w.sam)
    withdraw(engagement, user=w.sam, reason="Fees to correct")
    engagement.refresh_from_db()
    letter.refresh_from_db()
    assert engagement.status == S.PROPOSED and letter.status == LetterStatus.WITHDRAWN
