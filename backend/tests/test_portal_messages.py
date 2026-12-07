"""O-05-T10 — portal messages: threads between an organisation and the practice that serves it.
Acceptance: "Message visible only to org + assigned practice" — the organisation's portal members
and the practice's staff who work on it read and write; another organisation, an unassigned
accountant of the same practice and another practice get 404; bodies are sanitised; attachments
are the organisation's own documents; unread counts; tenant and practice sweeps."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.files.models import Document
from numo9.notifications.models import Notification
from numo9.portal.models import PortalMessage, sanitise_body
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests import practice_sweep
from tests.portal_helpers import browser
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import document
from tests.workspace_helpers import client_org, practice, user

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def _start(w: EngagementWorld, **extra: Any) -> dict[str, Any]:
    answer = browser(w.ana).post(
        f"/api/v1/o/{w.maple.public_id}/portal/threads",
        {"subject": "Year-end questions", "body": "Do you need the bank statements?", **extra},
        content_type="application/json",
    )
    assert answer.status_code == 201, answer.content
    body: dict[str, Any] = answer.json()
    return body


def test_org_and_assigned_practice_talk_with_unread_counts(
    w: EngagementWorld, django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        thread = _start(w)
    assert thread["practice"]["name"] == "Lakeview CPA" and thread["unread"] == 0
    assert [m["author"]["side"] for m in thread["messages"]] == ["organisation"]
    # The assigned accountant hears about it and sees it unread.
    with org_context(w.maple):
        told = Notification.objects.filter(recipient=w.sam).values_list("title_key", flat=True)
        assert list(told) == ["notifications.portal.message"]
    sam = browser(w.sam)
    listed = sam.get("/api/v1/practice/portal-threads", {"practice": str(w.firm.public_id)}).json()
    assert [(t["subject"], t["unread"]) for t in listed["threads"]] == [("Year-end questions", 1)]
    url = f"/api/v1/practice/portal-threads/{thread['id']}"
    detail = sam.get(url, {"practice": str(w.firm.public_id)}).json()
    assert detail["messages"][0]["body"] == "Do you need the bank statements?"
    reply = sam.post(
        url,
        {"practice": str(w.firm.public_id), "body": "Yes please — December too."},
        content_type="application/json",
    )
    assert reply.status_code == 201 and reply.json()["author"]["side"] == "practice"
    assert (
        sam.get("/api/v1/practice/portal-threads", {"practice": str(w.firm.public_id)}).json()[
            "unread"
        ]
        == 0
    )
    ana = browser(w.ana)
    mine = ana.get(f"/api/v1/o/{w.maple.public_id}/portal/threads").json()
    assert mine["unread"] == 1 and mine["threads"][0]["last_message"]["author"] == "Sam Patel"
    opened = ana.get(f"/api/v1/o/{w.maple.public_id}/portal/threads/{thread['id']}").json()
    assert [m["author"]["name"] for m in opened["messages"]] == ["Ana Owner", "Sam Patel"]
    assert ana.get(f"/api/v1/o/{w.maple.public_id}/portal/threads").json()["unread"] == 0
    # Every portal member of the organisation reads the organisation's threads.
    clerk = browser(w.clerk).get(f"/api/v1/o/{w.maple.public_id}/portal/threads").json()
    assert clerk["threads"][0]["unread"] == 2


def test_nobody_else_sees_the_messages(w: EngagementWorld) -> None:
    thread = _start(w)
    org_url = f"/api/v1/o/{w.maple.public_id}/portal/threads/{thread['id']}"
    # Another organisation's owner (portal member there): 404 on Maple's URL and its own.
    bo = user("bo@erable.ca", "Bo Érable")
    OrganisationMember.objects.create(organisation=w.erable, user=bo, role="owner")
    assert browser(bo).get(org_url).status_code == 404
    foreign = f"/api/v1/o/{w.erable.public_id}/portal/threads/{thread['id']}"
    assert browser(bo).get(foreign).status_code == 404
    assert browser(bo).get(f"/api/v1/o/{w.erable.public_id}/portal/threads").json()["threads"] == []
    # Kim: same practice, not assigned to Maple — nothing.
    kim = browser(w.kim)
    params = {"practice": str(w.firm.public_id)}
    assert kim.get("/api/v1/practice/portal-threads", params).json()["threads"] == []
    assert kim.get(f"/api/v1/practice/portal-threads/{thread['id']}", params).status_code == 404
    # Another practice's admin: 404.
    rival_admin = user("boss@rival.ca", "Rita Rival")
    rival = practice("Rival LLP", rival_admin)
    assert (
        browser(rival_admin)
        .get(f"/api/v1/practice/portal-threads/{thread['id']}", {"practice": str(rival.public_id)})
        .status_code
        == 404
    )
    # Sam reaches Maple's thread only through the practice API, never as a portal member.
    assert browser(w.sam).get(org_url).status_code == 404


def test_body_is_sanitised_and_attachments_are_the_organisations(w: EngagementWorld) -> None:
    assert sanitise_body("<b>Hi</b> <script>alert(1)</script>&amp; bye\x07") == "Hi & bye"
    mine = document(w.maple, "dec.pdf", by=w.ana)
    theirs = document(w.erable, "other.pdf")
    thread = _start(w, body="<p>Statement <i>attached</i></p>", attachments=[str(mine.public_id)])
    first = thread["messages"][0]
    assert first["body"] == "Statement attached"
    assert [a["name"] for a in first["attachments"]] == ["dec.pdf"]
    refused = browser(w.ana).post(
        f"/api/v1/o/{w.maple.public_id}/portal/threads/{thread['id']}/messages",
        {"body": "And this", "attachments": [str(theirs.public_id)]},
        content_type="application/json",
    )
    assert refused.status_code == 400 and "attachments" in refused.json()
    empty = browser(w.ana).post(
        f"/api/v1/o/{w.maple.public_id}/portal/threads/{thread['id']}/messages",
        {"body": "<script>x</script>"},
        content_type="application/json",
    )
    assert empty.status_code == 400 and "body" in empty.json()
    with org_context(w.maple):
        assert PortalMessage.objects.count() == 1
        assert Document.objects.filter(pk=mine.pk).exists()


def test_tenant_and_practice_sweeps(w: EngagementWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    results = run_sweep(urlconf="tests.portal_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    mine = _start(w)
    rival_admin = user("boss@rival.ca", "Rita Rival")
    rival = practice("Rival LLP", rival_admin)
    rival_client = client_org(rival, "Rival client", owner=user("o@rival-client.ca"))
    owner = OrganisationMember.objects.get(organisation=rival_client).user
    theirs = browser(owner).post(
        f"/api/v1/o/{rival_client.public_id}/portal/threads",
        {"subject": "Theirs", "body": "Hello"},
        content_type="application/json",
    )
    assert theirs.status_code == 201
    routes = practice_sweep.practice_routes(("numo9.portal.",))
    monkeypatch.setattr(
        practice_sweep,
        "practice_routes",
        lambda apps: [r for r in routes if r.startswith("api/v1/practice/")],
    )
    problems = practice_sweep.sweep(
        browser(w.admin_user),
        str(w.firm.public_id),
        str(rival.public_id),
        {"public_id": (mine["id"], theirs.json()["id"])},
        apps=("numo9.portal.",),
    )
    assert problems == []
