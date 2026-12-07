"""O-03-T14 — audit hooks and A-09 search entries of document requests (i18n: the backend
catalogues are checked by makemessages / check_i18n in the commit, the frontend's by
src/practice-requests/i18n.test.tsx).

Acceptance: audit rows are present — every step of a request's life writes one event in the
requested organisation's log, with the practice, the actor and the details. Also: a sent request
is found in the organisation's search by number, title and item label and opens the client's
checklist; drafts aren't found; another organisation never finds it; cancelling removes it.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.practice import docrequests
from numo9.practice.reminders import send_due_reminders
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import document, draft, items, sent, uploaded

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _events(org: Any) -> list[AuditEvent]:
    with org_context(org):
        return list(
            AuditEvent.objects.filter(action__startswith="practice.request.").order_by("pk")
        )


def test_every_step_is_audited_in_the_organisations_log(w: EngagementWorld) -> None:
    request = sent(w)
    t4, bank, _assets = items(request)
    docrequests.upload_received(t4, document(w.maple, "a.pdf", by=w.ana), user=w.ana)
    docrequests.reject(t4, user=w.sam, comment="Page 2 missing")
    uploaded(w, t4, "b.pdf")
    docrequests.accept(t4, user=w.sam)
    docrequests.mark_not_applicable(bank, user=w.ana, reason="No account", staff=False)
    other = sent(w, title="Other", due_date=dt.date(2027, 1, 20))
    send_due_reminders(dt.date(2027, 1, 18))
    docrequests.cancel(other, user=w.sam, reason="Client left")
    rows = _events(w.maple)
    assert [e.action.removeprefix("practice.request.") for e in rows] == [
        "created",
        "sent",
        "item_uploaded",
        "item_rejected",
        "item_uploaded",
        "item_accepted",
        "item_not_applicable",
        "completed",
        "created",
        "sent",
        "reminder_sent",
        "cancelled",
    ]
    assert {e.practice_id for e in rows} == {w.firm.pk}
    assert {e.organisation_id for e in rows} == {w.maple.pk}
    by = {e.action: e for e in rows}  # the last event of each action
    sends = [e for e in rows if e.action == "practice.request.sent"]
    assert [e.meta for e in sends] == [
        {"number": "REQ-0001", "recipients": 1},
        {"number": "REQ-0002", "recipients": 1},
    ]
    rejected = by["practice.request.item_rejected"]
    assert rejected.actor_user_id == w.sam.pk and rejected.meta["comment"] == "Page 2 missing"
    assert rejected.meta["label"] == "T4 slips"
    na = by["practice.request.item_not_applicable"]
    assert na.actor_user_id == w.ana.pk and na.meta["by_staff"] is False
    assert by["practice.request.reminder_sent"].meta["step"] == "before_2"
    assert by["practice.request.cancelled"].meta["reason"] == "Client left"
    assert _events(w.erable) == []  # never in another organisation's log


def _records(person: Any, org: Any, q: str) -> list[dict[str, Any]]:
    client = Client()
    client.force_login(person)
    response = client.get(f"/api/v1/o/{org.public_id}/search", {"q": q})
    assert response.status_code == 200, response.content
    return [r for r in response.json()["records"] if r["type"] == "practice.documentrequest"]


def test_sent_requests_are_found_in_the_organisations_search(w: EngagementWorld) -> None:
    request = sent(w)
    draft(w, title="Secret draft")
    [first] = _records(w.ana, w.maple, "REQ-0001")
    assert (first["title"], first["code"]) == ("Year-end 2026", "REQ-0001")
    assert first["url"] == f"/o/{w.maple.public_id}/document-requests/{request.public_id}"
    assert "Lakeview CPA" in first["subtitle"]
    assert _records(w.ana, w.maple, "year-end")[0]["code"] == "REQ-0001"
    assert _records(w.ana, w.maple, "feuillets")[0]["code"] == "REQ-0001"  # an item's label
    assert _records(w.ana, w.maple, "secret") == []  # drafts aren't findable
    assert _records(w.sam, w.maple, "REQ-0001")[0]["code"] == "REQ-0001"  # staff in the org
    from numo9.tenancy.models import OrganisationMember, OrganisationRole
    from tests.workspace_helpers import user

    eve = user("eve@erable.ca")
    OrganisationMember.objects.create(organisation=w.erable, user=eve, role=OrganisationRole.OWNER)
    assert _records(eve, w.erable, "REQ-0001") == []
    docrequests.cancel(request, user=w.sam, reason="Client left")
    assert _records(w.ana, w.maple, "REQ-0001") == []
