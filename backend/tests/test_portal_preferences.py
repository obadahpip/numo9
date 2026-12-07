"""O-05-T17 — notification preferences per portal user and event type (in the app / by email).
Acceptance: "Opt-out respected" — a portal user who turns off an event type's email gets no email
for it (messages through A-07 notify; document requests and engagement letters through their
direct emails) while keeping the in-app notification; turning in-app off too leaves nothing; other
people and other event types are unaffected; mandatory events always arrive."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.notifications.models import EmailMessage, Notification
from numo9.notifications.services import channels_for
from numo9.portal.preferences import event_type_of
from numo9.tenancy.context import org_context
from tests.portal_helpers import browser
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import draft

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def _set(w: EngagementWorld, **body: Any) -> dict[str, Any]:
    answer = browser(w.ana).put(
        f"/api/v1/o/{w.maple.public_id}/portal/notifications",
        body,
        content_type="application/json",
    )
    assert answer.status_code == 200, answer.content
    result: dict[str, Any] = answer.json()
    return result


def test_event_types_and_defaults(w: EngagementWorld) -> None:
    assert event_type_of("portal.message") == "messages"
    assert event_type_of("practice.request.sent") == "document_requests"
    assert event_type_of("practice.engagement.signature") == "signatures"
    assert event_type_of("billing.payment_failed") == "subscription"
    assert event_type_of("jobs.finished") is None
    listed = browser(w.ana).get(f"/api/v1/o/{w.maple.public_id}/portal/notifications").json()
    assert [(p["event_type"], p["in_app"], p["email"]) for p in listed["preferences"]] == [
        ("messages", True, True),
        ("signatures", True, True),
        ("document_requests", True, True),
        ("approvals", True, True),
        ("tax_payments", True, True),
        ("subscription", True, True),
    ]
    bad = browser(w.ana).put(
        f"/api/v1/o/{w.maple.public_id}/portal/notifications",
        {"event_type": "nope", "email": False},
        content_type="application/json",
    )
    assert bad.status_code == 400


def test_opt_out_is_respected(w: EngagementWorld, django_capture_on_commit_callbacks: Any) -> None:
    assert _set(w, event_type="messages", email=False) == {
        "event_type": "messages",
        "label": "Messages from your accountant",
        "in_app": True,
        "email": False,
    }
    with org_context(w.maple):
        assert channels_for(w.ana, "portal.message") == ["in_app"]
        assert channels_for(w.clerk, "portal.message") == ["in_app", "email"]  # not her choice
    # A practice message to Ana: in the app, no email.
    with django_capture_on_commit_callbacks(execute=True):
        started = browser(w.sam).post(
            "/api/v1/practice/portal-threads",
            {
                "practice": str(w.firm.public_id),
                "organisation": str(w.maple.public_id),
                "subject": "Year-end",
                "body": "Please send the bank statements.",
            },
            content_type="application/json",
        )
    assert started.status_code == 201, started.content
    with org_context(w.maple):
        assert Notification.objects.filter(recipient=w.ana).count() == 1
    assert not EmailMessage.platform_messages.filter(to_email=w.ana.email).exists()
    # Document requests: email off → the request's email to the owner isn't sent.
    _set(w, event_type="document_requests", email=False)
    from numo9.practice import docrequests

    docrequests.send(draft(w), user=w.sam)
    assert not EmailMessage.platform_messages.filter(kind="practice.request.sent").exists()
    # In-app off too: nothing at all for messages.
    _set(w, event_type="messages", in_app=False)
    with org_context(w.maple):
        assert channels_for(w.ana, "portal.message") == []
        assert channels_for(w.ana, "security.new_device") == ["in_app", "email"]  # mandatory


def test_document_request_email_still_goes_to_others(w: EngagementWorld) -> None:
    from numo9.practice import docrequests

    docrequests.send(draft(w), user=w.sam)
    assert [
        m.to_email for m in EmailMessage.platform_messages.filter(kind="practice.request.sent")
    ] == [w.ana.email]
