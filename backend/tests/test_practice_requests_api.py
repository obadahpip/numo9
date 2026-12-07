"""O-03-T07 — the practice's document request API (templates, list / create / detail / patch,
send, cancel) and the review endpoint (accept / reject with comment / N/A / reopen); permissions
practice.requests.view / manage / review.

Acceptance: an owner can't accept their own upload — the review endpoint is practice staff only
(the owner gets 404), and nobody accepts a file they uploaded (409). Also: the flow from template
to completion through the API, filters, send without an owner (409 + invite link), the reviewer
reviews but can't build, read-only staff can't review, an unassigned accountant sees nothing,
practice sweep, OpenAPI.
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.files.models import Document, DocumentStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import PracticeRole
from tests.files_helpers import PDF
from tests.practice_helpers import EngagementWorld
from tests.practice_sweep import sweep

pytestmark = pytest.mark.django_db
API = "/api/v1/practice"


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


def _post(browser: Client, path: str, body: dict[str, Any] | None = None) -> Any:
    return browser.post(path, body or {}, content_type="application/json")


def _create(w: EngagementWorld, browser: Client, **body: Any) -> Any:
    values = {
        "practice": str(w.firm.public_id),
        "organisation": str(w.maple.public_id),
        "title": "Year-end 2026",
        "tax_year": 2026,
        "period": "2026-12",
        "due_date": "2027-02-15",
        "items": [
            {"label": "T4 slips", "label_fr": "Feuillets T4", "due_date": "2027-02-01"},
            {"label": "Asset invoices", "required": False},
        ],
        **body,
    }
    return _post(browser, f"{API}/document-requests", values)


def assign(org: Any, firm: Any, staff: Any) -> None:
    from numo9.tenancy.models import PracticeAssignment

    found = PracticeAssignment.objects.filter(practice=firm, organisation=org).first()
    assert found is not None
    found.assigned_staff.add(staff)


def _clean_all(org: Any) -> None:
    with org_context(org):
        Document.objects.update(status=DocumentStatus.CLEAN)


def test_openapi_documents_every_endpoint(w: EngagementWorld) -> None:
    paths = yaml.safe_load(_browser(w.sam).get("/api/schema/").content)["paths"]
    for path, methods in {
        "/api/v1/practice/document-request-templates": {"get"},
        "/api/v1/practice/document-requests": {"get", "post"},
        "/api/v1/practice/document-requests/{request_id}": {"get", "patch"},
        "/api/v1/practice/document-requests/{request_id}/send": {"post"},
        "/api/v1/practice/document-requests/{request_id}/cancel": {"post"},
        "/api/v1/practice/document-requests/{request_id}/items/{item_id}/review": {"post"},
        "/api/v1/o/{org}/document-requests": {"get"},
        "/api/v1/o/{org}/document-requests/{request_id}": {"get"},
        "/api/v1/o/{org}/document-requests/{request_id}/items/{item_id}/upload": {"post"},
        "/api/v1/o/{org}/document-requests/{request_id}/items/{item_id}/not-applicable": {"post"},
    }.items():
        assert set(paths[path]) >= methods, path


def test_flow_from_template_to_completion(w: EngagementWorld) -> None:
    sam, ana, admin = _browser(w.sam), _browser(w.ana), _browser(w.admin_user)
    templates = sam.get(f"{API}/document-request-templates?practice={w.firm.public_id}").json()
    names = [t["name"] for t in templates["templates"]]
    assert names == ["GST/HST quarter", "New client", "Payroll onboarding", "Year-end"]
    assert templates["organisations"] == [
        {"id": str(w.maple.public_id), "name": "Maple & Pine Supply Co.", "has_owner": True}
    ]
    year_end = next(t for t in templates["templates"] if t["seed_key"] == "year_end")
    from_template = _create(w, sam, template=year_end["id"], items=None)
    assert from_template.status_code == 400  # items: null is not a list
    built = _create(w, sam, template=year_end["id"])
    assert built.status_code == 201, built.json()
    rid = built.json()["id"]
    assert built.json()["status"] == "draft" and built.json()["template"] == year_end["id"]
    assert [i["label"] for i in built.json()["items"]] == ["T4 slips", "Asset invoices"]
    reordered = sam.patch(
        f"{API}/document-requests/{rid}",
        {
            "message": "Thanks!",
            "items": [{"label": "Asset invoices", "required": False}, {"label": "T4 slips"}],
        },
        content_type="application/json",
    )
    assert reordered.status_code == 200
    assert [(i["label"], i["position"]) for i in reordered.json()["items"]] == [
        ("Asset invoices", 1),
        ("T4 slips", 2),
    ]
    sent = _post(sam, f"{API}/document-requests/{rid}/send")
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    assert sent.json()["owners"] == [{"id": str(w.ana.public_id), "name": "Ana Owner"}]
    locked = sam.patch(
        f"{API}/document-requests/{rid}", {"items": []}, content_type="application/json"
    )
    assert locked.status_code == 400 and locked.json()["code"] == "practice.request.locked"

    base = f"{API}/document-requests?practice={w.firm.public_id}"
    assert sam.get(base).json()["count"] == 1
    assert sam.get(f"{base}&status=draft").json()["count"] == 0
    assert sam.get(f"{base}&outstanding=yes").json()["count"] == 1
    assert sam.get(f"{base}&q=year-end").json()["count"] == 1
    assert sam.get(f"{base}&organisation={w.erable.public_id}").json()["count"] == 0

    t4 = sent.json()["items"][1]
    upload_url = f"/api/v1/o/{w.maple.public_id}/document-requests/{rid}/items/{t4['id']}/upload"
    assert ana.post(upload_url, {"file": SimpleUploadedFile("t4.pdf", PDF)}).status_code == 201
    review = f"{API}/document-requests/{rid}/items/{t4['id']}/review"
    scanning = _post(sam, review, {"action": "accept"})
    assert scanning.status_code == 409 and scanning.json()["code"] == "practice.request.not_scanned"
    _clean_all(w.maple)
    # The owner who uploaded it isn't practice staff: the review endpoint doesn't exist for her.
    assert _post(ana, review, {"action": "accept"}).status_code == 404
    rejected = _post(sam, review, {"action": "reject", "comment": ""})
    assert rejected.status_code == 400 and rejected.json()["code"] == "practice.request.comment"
    accepted = _post(sam, review, {"action": "accept"})
    assert accepted.status_code == 200
    item = accepted.json()["items"][1]
    assert item["status"] == "accepted" and item["reviewed_by"]["name"] == "Sam Patel"
    assert accepted.json()["progress"]["percent"] == 100  # the only required item
    assert accepted.json()["status"] == "completed"
    closed = _post(admin, f"{API}/document-requests/{rid}/cancel", {"reason": "x"})
    assert closed.status_code == 409 and closed.json()["code"] == "practice.request.closed"


def test_nobody_accepts_their_own_upload(w: EngagementWorld) -> None:
    sam, admin = _browser(w.sam), _browser(w.admin_user)
    created = _create(w, sam, send=True)
    rid, item = created.json()["id"], created.json()["items"][0]["id"]
    # Sam uploads on the client's behalf (he works on Maple & Pine's books).
    upload_url = f"/api/v1/o/{w.maple.public_id}/document-requests/{rid}/items/{item}/upload"
    assert sam.post(upload_url, {"file": SimpleUploadedFile("t4.pdf", PDF)}).status_code == 201
    _clean_all(w.maple)
    review = f"{API}/document-requests/{rid}/items/{item}/review"
    own = _post(sam, review, {"action": "accept"})
    assert own.status_code == 409 and own.json()["code"] == "practice.request.own_upload"
    assert _post(admin, review, {"action": "accept"}).status_code == 200


def test_send_without_owner_and_roles(w: EngagementWorld) -> None:
    from tests.workspace_helpers import member, user

    admin, sam, kim = _browser(w.admin_user), _browser(w.sam), _browser(w.kim)
    orphan = _create(w, admin, organisation=str(w.erable.public_id))
    assert orphan.status_code == 201
    refused = _post(admin, f"{API}/document-requests/{orphan.json()['id']}/send")
    assert refused.status_code == 409 and refused.json()["code"] == "practice.request.no_owner"
    assert refused.json()["invite"] == f"/o/{w.erable.public_id}/settings/users"
    # Kim isn't assigned to Maple & Pine: its requests don't exist for her.
    mine = _create(w, sam, send=True).json()
    assert kim.get(f"{API}/document-requests/{mine['id']}").status_code == 404
    assert _create(w, kim).status_code == 404
    # A reviewer reviews but doesn't build; read-only staff do neither.
    rita = user("rita@lakeview.ca", "Rita Reviewer")
    assign(w.maple, w.firm, member(w.firm, rita, PracticeRole.REVIEWER))
    reviewer = _browser(rita)
    assert _create(w, reviewer).status_code == 403
    na = _post(
        reviewer,
        f"{API}/document-requests/{mine['id']}/items/{mine['items'][1]['id']}/review",
        {"action": "na", "comment": "Nothing bought"},
    )
    assert na.status_code == 200 and na.json()["items"][1]["status"] == "na"
    roy = user("roy@lakeview.ca", "Roy Readonly")
    assign(w.maple, w.firm, member(w.firm, roy, PracticeRole.READ_ONLY))
    reader = _browser(roy)
    assert reader.get(f"{API}/document-requests/{mine['id']}").status_code == 200
    refused_review = _post(
        reader,
        f"{API}/document-requests/{mine['id']}/items/{mine['items'][0]['id']}/review",
        {"action": "na", "comment": "x"},
    )
    assert refused_review.status_code == 403


def test_practice_sweep(w: EngagementWorld) -> None:
    from numo9.practice import docrequests
    from numo9.practice.docrequests import ItemInput
    from tests.workspace_helpers import client_org, practice, user

    mine = _create(w, _browser(w.sam), send=True).json()
    rival_admin = user("boss@rival.ca")
    rival = practice("Rival LLP", rival_admin)
    rival_client = client_org(rival, "Rival client", owner=user("o@rival-client.ca"))
    theirs = docrequests.create_request(rival, rival_client, items=[ItemInput("Bank")])
    docrequests.send(theirs)
    their_item = docrequests.items_of(theirs)[0]
    problems = sweep(
        _browser(w.admin_user),
        str(w.firm.public_id),
        str(rival.public_id),
        {
            "request_id": (mine["id"], theirs.public_id),
            "item_id": (mine["items"][0]["id"], their_item.public_id),
            "org": (w.maple.public_id, rival_client.public_id),
        },
    )
    assert [p for p in problems if "document-request" in p] == []
