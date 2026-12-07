"""O-03-T15 — document requests, deliverable acceptance end to end: isolation (an upload to
another organisation is impossible), the state machine through the API, reminders.

Deliverable acceptance (O-03 card): uploads land in the requesting organisation's documents,
tagged with the request's period and tax year, never in another organisation; reminders stop on
completion. The unit suites cover each piece (models, service, upload, review API, reminders, tile,
audit / search); this file walks the flow F5 through the public endpoints and attacks it:

- isolation — the owner of organisation 1, staff of the practice assigned to organisation 1 only,
  and another practice try every combination of URL organisation × request × item to put a file
  into (or read, or answer) organisation 2's request: all 404, no document stored anywhere else;
  a document of organisation 2 can't be linked to organisation 1's item; the tenant sweep of the
  practice URLconf (organisation-scoped routes) and the practice sweep pass;
- state machine — create → send → upload → reject (comment) → replace (v2) → accept → N/A →
  completed through the API; refused moves answer 409 with the allowed targets;
- reminders — the daily job sends the 10-day reminder, none on the same day again, none after the
  request completes.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from numo9.files.models import Document, DocumentStatus
from numo9.practice import docrequests
from numo9.practice.docrequests import ItemInput
from numo9.practice.models import DocumentRequest, DocumentRequestReminder
from numo9.practice.reminders import send_due_reminders
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember, OrganisationRole
from numo9.tenancy.sweep import run_sweep
from tests.files_helpers import PDF, png
from tests.practice_helpers import EngagementWorld
from tests.practice_sweep import sweep
from tests.request_helpers import document, items
from tests.workspace_helpers import client_org, practice, user

pytestmark = pytest.mark.django_db
API = "/api/v1/practice/document-requests"


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


def _post(browser: Client, url: str, body: dict[str, Any] | None = None) -> Any:
    return browser.post(url, body or {}, content_type="application/json")


def _docs(org: Any) -> list[Document]:
    with org_context(org):
        return list(Document.objects.filter(deleted_at__isnull=True))


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    world = EngagementWorld()
    OrganisationMember.objects.create(
        organisation=world.erable,
        user=user("eve@erable.ca", "Eve Erable"),
        role=OrganisationRole.OWNER,
    )
    return world


def _eve(w: EngagementWorld) -> Any:
    return OrganisationMember.objects.get(organisation=w.erable, role=OrganisationRole.OWNER).user


def _create_and_send(w: EngagementWorld, browser: Client, organisation: Any) -> dict[str, Any]:
    created = _post(
        browser,
        API,
        {
            "practice": str(w.firm.public_id),
            "organisation": str(organisation.public_id),
            "title": "Year-end 2026",
            "tax_year": 2026,
            "period": "2026-12",
            "due_date": "2027-02-15",
            "items": [{"label": "T4 slips"}, {"label": "Bank statements"}],
            "send": True,
        },
    )
    assert created.status_code == 201, created.json()
    assert created.json()["status"] == "sent"
    return dict(created.json())


def test_an_upload_to_another_organisation_is_impossible(w: EngagementWorld) -> None:
    admin = _browser(w.admin_user)
    maple = _create_and_send(w, admin, w.maple)
    erable = _create_and_send(w, admin, w.erable)
    orgs = {"maple": w.maple, "erable": w.erable}
    requests = {"maple": maple, "erable": erable}
    attackers = {
        "Ana (owner of Maple)": (_browser(w.ana), "maple"),
        "Sam (staff assigned to Maple only)": (_browser(w.sam), "maple"),
    }
    for name, (browser, home) in attackers.items():
        for url_org, org in orgs.items():
            for req_org, req in requests.items():
                if url_org == home and req_org == home:
                    continue  # their own request through their own organisation
                for item in req["items"]:
                    base = f"/api/v1/o/{org.public_id}/document-requests/{req['id']}"
                    upload = browser.post(
                        f"{base}/items/{item['id']}/upload",
                        {"file": SimpleUploadedFile("x.pdf", PDF)},
                    )
                    assert upload.status_code == 404, (name, url_org, req_org)
                    na = _post(
                        browser, f"{base}/items/{item['id']}/not-applicable", {"reason": "x"}
                    )
                    assert na.status_code == 404, (name, url_org, req_org)
                    assert browser.get(base).status_code == 404, (name, url_org, req_org)
    # Another practice's staff: nothing of Lakeview's exists for them.
    rival_admin = user("boss@rival.ca")
    practice("Rival LLP", rival_admin)
    rival = _browser(rival_admin)
    assert rival.get(f"{API}/{erable['id']}").status_code == 404
    review = f"{API}/{erable['id']}/items/{erable['items'][0]['id']}/review"
    assert _post(rival, review, {"action": "accept"}).status_code == 404
    assert _docs(w.erable) == [] and _docs(w.maple) == []
    # The service refuses a document of another organisation for an item.
    theirs = document(w.erable, "theirs.pdf")
    [maple_row] = DocumentRequest._base_manager.filter(public_id=maple["id"])
    with pytest.raises(ValidationError):
        docrequests.link_document(items(maple_row)[0], theirs, user=w.ana)
    # Eve's legitimate upload lands in Érable only.
    eve = _browser(_eve(w))
    url = (
        f"/api/v1/o/{w.erable.public_id}/document-requests/{erable['id']}"
        f"/items/{erable['items'][0]['id']}/upload"
    )
    assert eve.post(url, {"file": SimpleUploadedFile("t4.pdf", PDF)}).status_code == 201
    assert len(_docs(w.erable)) == 2 and _docs(w.maple) == []


def test_sweeps(w: EngagementWorld) -> None:
    admin = _browser(w.admin_user)
    mine = _create_and_send(w, admin, w.maple)
    rival_admin = user("boss2@rival.ca")
    rival = practice("Rival LLP", rival_admin)
    rival_client = client_org(rival, "Rival client", owner=user("o@rival-client.ca"))
    theirs = docrequests.create_request(rival, rival_client, items=[ItemInput("Bank")])
    docrequests.send(theirs)
    problems = sweep(
        admin,
        str(w.firm.public_id),
        str(rival.public_id),
        {
            "request_id": (mine["id"], theirs.public_id),
            "item_id": (mine["items"][0]["id"], items(theirs)[0].public_id),
            "org": (w.maple.public_id, rival_client.public_id),
        },
    )
    assert [p for p in problems if "document-request" in p] == []
    results = run_sweep(urlconf="tests.practice_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    assert any(r.kind == "scoped" for r in results)


def test_flow_state_machine_and_reminders(w: EngagementWorld) -> None:
    sam, ana, admin = _browser(w.sam), _browser(w.ana), _browser(w.admin_user)
    req = _create_and_send(w, sam, w.maple)
    rid = req["id"]
    t4, bank = (i["id"] for i in req["items"])
    portal = f"/api/v1/o/{w.maple.public_id}/document-requests/{rid}"
    review = f"{API}/{rid}/items"
    # Reminders: sent on 2027-01-25 (backdated), the 10-day step once.
    DocumentRequest._base_manager.filter(public_id=rid).update(
        sent_at=timezone.make_aware(dt.datetime(2027, 1, 25, 9))
    )
    assert send_due_reminders(dt.date(2027, 2, 5))["sent"] == {"before_10": 1}
    assert send_due_reminders(dt.date(2027, 2, 5))["total"] == 0

    uploaded = ana.post(f"{portal}/items/{t4}/upload", {"file": SimpleUploadedFile("t4.pdf", PDF)})
    assert uploaded.status_code == 201
    refused = _post(sam, f"{review}/{t4}/review", {"action": "reopen"})
    assert refused.status_code == 409 and "accepted" in refused.json()["allowed"]
    rejected = _post(sam, f"{review}/{t4}/review", {"action": "reject", "comment": "Blurry"})
    assert rejected.json()["items"][0]["status"] == "rejected"
    replaced = ana.post(
        f"{portal}/items/{t4}/upload", {"file": SimpleUploadedFile("t4.png", png())}
    )
    versions = [(u["version"], u["current"]) for u in replaced.json()["items"][0]["uploads"]]
    assert versions == [(2, True), (1, False)]
    with org_context(w.maple):
        Document.objects.update(status=DocumentStatus.CLEAN)  # the scan job ran
        stored = list(Document.objects.filter(deleted_at__isnull=True))
    assert len(stored) == 2
    assert {(d.period, d.tax_year) for d in stored} == {("2026-12", 2026)}  # tagged
    assert all("document-request" in d.tags for d in stored)
    accepted = _post(sam, f"{review}/{t4}/review", {"action": "accept"})
    assert accepted.json()["progress"]["percent"] == 50
    na = _post(ana, f"{portal}/items/{bank}/not-applicable", {"reason": "No bank account"})
    assert na.json()["status"] == "completed" and na.json()["progress"]["percent"] == 100
    # Completed: no more reminders, no more uploads, no more reviews.
    assert send_due_reminders(dt.date(2027, 2, 10))["total"] == 0
    assert send_due_reminders(dt.date(2027, 2, 20))["total"] == 0
    assert DocumentRequestReminder._base_manager.filter(request__public_id=rid).count() == 1
    late = ana.post(f"{portal}/items/{t4}/upload", {"file": SimpleUploadedFile("x.pdf", PDF)})
    assert late.status_code == 409 and late.json()["code"] == "practice.request.closed"
    reopen = _post(admin, f"{review}/{bank}/review", {"action": "reopen"})
    assert reopen.status_code == 409 and reopen.json()["code"] == "practice.request.closed"
