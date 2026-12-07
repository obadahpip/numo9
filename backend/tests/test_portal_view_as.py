"""O-05-T16 — "view as client" for practice staff: read-only session flag, audited, banner data.
Acceptance: "Write attempts blocked; audit entry written" — while Sam views Maple's portal, any
write to Maple's API answers 403 portal.view_as.read_only and writes the audit event; starting and
ending are audited; only staff who serve the organisation may start it."""

from __future__ import annotations

import pytest

from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from tests.portal_helpers import browser
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def _actions(w: EngagementWorld) -> list[str]:
    with org_context(w.maple):
        return list(
            AuditEvent.objects.filter(action__startswith="portal.view_as.")
            .order_by("pk")
            .values_list("action", flat=True)
        )


def test_view_as_is_read_only_and_audited(w: EngagementWorld) -> None:
    base = f"/api/v1/o/{w.maple.public_id}/portal/"
    sam = browser(w.sam)
    assert sam.get(base + "session").status_code == 404  # not a portal member
    started = sam.post(base + "view-as")
    assert started.status_code == 200, started.content
    body = started.json()
    assert body["view_as"] == {"practice": "Lakeview CPA", "read_only": True}
    assert body["person"]["role"] is None
    assert sam.get(base + "session").json()["view_as"]["practice"] == "Lakeview CPA"
    assert sam.get(base + "home").status_code == 200
    blocked = sam.post(
        base + "threads", {"subject": "Hi", "body": "Hello"}, content_type="application/json"
    )
    assert blocked.status_code == 403 and blocked.json()["code"] == "portal.view_as.read_only"
    # Any write to the organisation, not only the portal's.
    other = sam.post(f"/api/v1/o/{w.maple.public_id}/notifications/read-all")
    assert other.status_code == 403 and other.json()["code"] == "portal.view_as.read_only"
    with org_context(w.maple):
        event = AuditEvent.objects.filter(action="portal.view_as.write_blocked").first()
        assert event is not None and event.changes["method"] == [None, "POST"]
    assert sam.delete(base + "view-as").status_code == 204
    assert sam.get(base + "home").status_code == 404
    assert _actions(w) == [
        "portal.view_as.started",
        "portal.view_as.write_blocked",
        "portal.view_as.write_blocked",
        "portal.view_as.ended",
    ]


def test_only_staff_who_serve_the_organisation(w: EngagementWorld) -> None:
    base = f"/api/v1/o/{w.maple.public_id}/portal/"
    assert browser(w.kim).post(base + "view-as").status_code == 404  # same practice, unassigned
    assert browser(w.ana).post(base + "view-as").status_code == 404  # an owner, not staff
    assert browser(w.sam).delete(base + "view-as").status_code == 404  # nothing to end
    assert _actions(w) == []
