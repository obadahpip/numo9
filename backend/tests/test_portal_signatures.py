"""O-05-T12 — signing the engagement letter in the portal on the O-02 flow: consent text, typed
name, evidence summary. Acceptance: "Signed → engagement engaged". Also: the typed name must be
the account's, the consent box is required, only an Owner signs, another organisation sees
nothing, the typed name is in the audit event."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import EngagementStatus
from numo9.practice.signature_flow import send_for_signature
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.portal_helpers import browser
from tests.practice_helpers import EngagementWorld
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def _letter(w: EngagementWorld) -> Any:
    engagement = create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    return send_for_signature(engagement, user=w.sam)


def test_signed_moves_the_engagement_to_engaged(w: EngagementWorld) -> None:
    letter = _letter(w)
    base = f"/api/v1/o/{w.maple.public_id}/portal/signatures"
    ana = browser(w.ana)
    listed = ana.get(base).json()
    assert listed["may_sign"] is True and listed["signed"] == []
    [pending] = listed["pending"]
    assert pending["id"] == str(letter.public_id)
    assert pending["engagement"]["practice"] == "Lakeview CPA"
    assert "agree to its terms on behalf of Maple & Pine Supply Co." in pending["consent"]
    assert pending["sha256"] and pending["document"]
    url = f"{base}/{letter.public_id}/sign"
    wrong = ana.post(
        url, {"consent": True, "typed_name": "Someone Else"}, content_type="application/json"
    )
    assert wrong.status_code == 400 and wrong.json()["code"] == "portal.signature.typed_name"
    unticked = ana.post(
        url, {"consent": False, "typed_name": "ana  OWNER"}, content_type="application/json"
    )
    assert unticked.status_code == 400 and unticked.json()["code"] == "practice.signature.consent"
    clerk = browser(w.clerk).post(
        url, {"consent": True, "typed_name": "Cal Clerk"}, content_type="application/json"
    )
    assert clerk.status_code == 403
    signed = ana.post(
        url,
        {"consent": True, "typed_name": "ana  OWNER"},
        content_type="application/json",
        HTTP_USER_AGENT="Firefox/140",
        REMOTE_ADDR="203.0.113.7",
    )
    assert signed.status_code == 200, signed.content
    body = signed.json()
    assert body["status"] == "signed"
    assert body["engagement"]["status"] == EngagementStatus.ENGAGED
    assert body["signer"]["name"] == "Ana Owner" and body["signed_at"]
    assert body["signer_ip"] == "203.0.113.7" and body["signer_user_agent"] == "Firefox/140"
    assert body["certificate"] and body["certificate_sha256"]
    assert "on behalf of Maple & Pine Supply Co." in body["consent"]
    letter.engagement.refresh_from_db()
    assert letter.engagement.status == EngagementStatus.ENGAGED
    with org_context(w.maple):
        event = AuditEvent.objects.filter(action="portal.letter.signed").get()
        assert event.changes["typed_name"] == [None, "ana OWNER"]
    after = ana.get(base).json()
    assert after["pending"] == [] and [s["id"] for s in after["signed"]] == [str(letter.public_id)]
    again = ana.post(
        url, {"consent": True, "typed_name": "Ana Owner"}, content_type="application/json"
    )
    assert again.status_code == 409  # signed: locked


def test_another_organisation_sees_nothing(w: EngagementWorld) -> None:
    letter = _letter(w)
    bo = user("bo@erable.ca", "Bo Érable")
    OrganisationMember.objects.create(organisation=w.erable, user=bo, role="owner")
    theirs = browser(bo)
    assert theirs.get(f"/api/v1/o/{w.erable.public_id}/portal/signatures").json()["pending"] == []
    for org in (w.erable, w.maple):
        url = f"/api/v1/o/{org.public_id}/portal/signatures/{letter.public_id}"
        assert theirs.get(url).status_code == 404
        assert (
            theirs.post(
                f"{url}/sign",
                {"consent": True, "typed_name": "Bo Érable"},
                content_type="application/json",
            ).status_code
            == 404
        )
