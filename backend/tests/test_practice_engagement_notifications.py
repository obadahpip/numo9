"""O-02-T16 — notifications: the organisation's owner is told on "awaiting signature", the staff on
"engaged" (A-07 templates, English / French keys).

Acceptance: the emails are logged for sending (the Mailpit harness reads the same log) with the
right language key — a French-speaking owner gets the fr-ca template.
"""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.notifications.models import EmailMessage
from numo9.practice import catalogue
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.signature_flow import send_for_signature, sign
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    return EngagementWorld()


def _mail(kind: str) -> list[EmailMessage]:
    return list(EmailMessage.platform_messages.filter(kind=kind).order_by("pk"))


def test_owner_asked_to_sign_in_her_language_staff_told_engaged(w: EngagementWorld) -> None:
    w.ana.locale = "fr-CA"
    w.ana.save()
    engagement = create_engagement(
        w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)], owner_staff=w.sam_member
    )
    letter = send_for_signature(engagement, user=w.sam)
    asked = _mail("practice.engagement.signature")
    assert [(m.to_email, m.language) for m in asked] == [("ana@mapleandpine.ca", "fr-ca")]
    assert asked[0].subject == "Lettre de mission de Lakeview CPA à signer — ENG-0001"
    assert "Seul un propriétaire de Maple & Pine Supply Co. peut la signer." in asked[0].text_body
    assert f"/o/{w.maple.public_id}/home" in asked[0].text_body
    assert _mail("practice.engagement.engaged") == []
    sign(letter, user=w.ana, consent=True)
    told = _mail("practice.engagement.engaged")
    assert [(m.to_email, m.language) for m in told] == [("sam@lakeview.ca", "en-ca")]
    assert told[0].subject == "Maple & Pine Supply Co. — ENG-0001 is engaged"
    assert "Ana Owner signed the engagement letter" in told[0].text_body
    assert f"/engagements/{engagement.public_id}" in told[0].text_body
