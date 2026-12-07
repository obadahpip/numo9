"""O-02-T11 — ``/api/v1/practice/engagements`` (+ transition, send-for-signature, bill) and the
organisation's signature endpoints; permissions practice.engagements.*.

Acceptance: an organisation the user isn't assigned to → 404; a refused transition → 409 with the
reason. Also: create / list filters / detail with activity / patch; send-for-signature → the owner
signs through the organisation endpoint (evidence with IP and browser); bill (admin only);
practice sweep and tenant sweep; OpenAPI.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
import yaml
from django.test import Client

from numo9.ledger.template import load_template
from numo9.practice import catalogue
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import EngagementLetter
from numo9.tenancy.sweep import run_sweep
from tests.practice_helpers import EngagementWorld
from tests.practice_sweep import sweep

pytestmark = pytest.mark.django_db
API = "/api/v1/practice"


def _browser(person: Any) -> Client:
    browser = Client(HTTP_USER_AGENT="Firefox/132.0", REMOTE_ADDR="203.0.113.7")
    browser.force_login(person)
    return browser


@pytest.fixture
def w(s3: str, monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    world = EngagementWorld()
    load_template(world.books, "ON")
    return world


def _create(w: EngagementWorld, browser: Client, **body: Any) -> Any:
    values = {
        "practice": str(w.firm.public_id),
        "organisation": str(w.maple.public_id),
        "lines": [{"service": str(w.year_end.public_id)}],
        "owner": str(w.sam.public_id),
        "due_date": "2027-03-31",
        **body,
    }
    return browser.post(f"{API}/engagements", values, content_type="application/json")


def _post(browser: Client, path: str, body: dict[str, Any] | None = None) -> Any:
    return browser.post(path, body or {}, content_type="application/json")


def test_openapi_documents_every_endpoint(w: EngagementWorld) -> None:
    paths = yaml.safe_load(_browser(w.sam).get("/api/schema/").content)["paths"]
    for path, methods in {
        "/api/v1/practice/engagements": {"get", "post"},
        "/api/v1/practice/engagements/{engagement_id}": {"get", "patch"},
        "/api/v1/practice/engagements/{engagement_id}/transition": {"post"},
        "/api/v1/practice/engagements/{engagement_id}/send-for-signature": {"post"},
        "/api/v1/practice/engagements/{engagement_id}/bill": {"post"},
        "/api/v1/o/{org}/engagement-letters": {"get"},
        "/api/v1/o/{org}/engagement-letters/{letter_id}/sign": {"post"},
    }.items():
        assert set(paths[path]) >= methods, path


def test_full_flow_create_sign_move_bill(w: EngagementWorld) -> None:
    sam, admin, ana = _browser(w.sam), _browser(w.admin_user), _browser(w.ana)
    created = _create(w, sam)
    assert created.status_code == 201, created.json()
    eid = created.json()["id"]
    assert created.json()["next"] == ["cancelled", "engaged"]
    sent = _post(sam, f"{API}/engagements/{eid}/send-for-signature")
    assert sent.status_code == 200 and sent.json()["status"] == "awaiting_signature"
    pending = ana.get(f"/api/v1/o/{w.maple.public_id}/engagement-letters").json()["letters"]
    assert [p["engagement"]["number"] for p in pending] == ["ENG-0001"]
    letter_id = pending[0]["id"]
    clerk = _post(
        _browser(w.clerk),
        f"/api/v1/o/{w.maple.public_id}/engagement-letters/{letter_id}/sign",
        {"consent": True},
    )
    assert clerk.status_code == 403 and clerk.json()["code"] == "practice.signature.not_owner"
    signed = _post(
        ana, f"/api/v1/o/{w.maple.public_id}/engagement-letters/{letter_id}/sign", {"consent": True}
    )
    assert signed.status_code == 200, signed.json()
    evidence = signed.json()["letters"][0]
    assert (evidence["status"], evidence["signer_ip"], evidence["signer_user_agent"]) == (
        "signed",
        "203.0.113.7",
        "Firefox/132.0",
    )
    for to in ("in_progress", "in_review", "completed"):
        moved = _post(sam, f"{API}/engagements/{eid}/transition", {"to": to})
        assert moved.status_code == 200, moved.json()
    assert _post(sam, f"{API}/engagements/{eid}/bill").status_code == 403  # admins bill
    billed = _post(admin, f"{API}/engagements/{eid}/bill")
    assert billed.status_code == 200 and billed.json()["status"] == "billed"
    assert billed.json()["invoice"]["id"]
    again = _post(admin, f"{API}/engagements/{eid}/bill")
    assert again.status_code == 409 and again.json()["code"] == "practice.engagement.already_billed"
    activity = sam.get(f"{API}/engagements/{eid}").json()["activity"]
    assert [a["to"] for a in activity] == [
        "billed",
        "completed",
        "in_review",
        "in_progress",
        "engaged",
        "awaiting_signature",
        "proposed",
    ]
    assert "Ana Owner" in activity[4]["by"]


def test_refused_transition_is_409_with_the_reason(w: EngagementWorld) -> None:
    sam = _browser(w.sam)
    eid = _create(w, sam).json()["id"]
    wrong = _post(sam, f"{API}/engagements/{eid}/transition", {"to": "completed"})
    assert wrong.status_code == 409
    assert wrong.json()["code"] == "practice.engagement.invalid_transition"
    assert wrong.json()["allowed"] == ["awaiting_signature", "cancelled", "engaged"]
    no_reason = _post(sam, f"{API}/engagements/{eid}/transition", {"to": "cancelled"})
    assert no_reason.status_code == 409
    assert no_reason.json()["code"] == "practice.engagement.reason_required"


def test_unassigned_organisation_is_404(w: EngagementWorld) -> None:
    kim, sam = _browser(w.kim), _browser(w.sam)
    eid = _create(w, sam).json()["id"]
    assert kim.get(f"{API}/engagements/{eid}").status_code == 404
    assert _post(kim, f"{API}/engagements/{eid}/transition", {"to": "engaged"}).status_code == 404
    assert kim.get(f"{API}/engagements?practice={w.firm.public_id}").json()["count"] == 0
    assert _create(w, kim).status_code == 404
    erable = _create(w, sam, organisation=str(w.erable.public_id))
    assert erable.status_code == 404
    assert _browser(w.admin_user).get(f"{API}/engagements/{eid}").status_code == 200


def test_list_filters_and_patch(w: EngagementWorld) -> None:
    sam = _browser(w.sam)
    first = _create(w, sam).json()["id"]
    _create(
        w, sam, lines=[{"service": str(w.bookkeeping.public_id)}], owner=None, due_date="2027-01-31"
    )
    _post(sam, f"{API}/engagements/{first}/transition", {"to": "engaged", "reason": "Paper letter"})
    base = f"{API}/engagements?practice={w.firm.public_id}"
    listing = sam.get(base).json()
    assert listing["count"] == 2 and listing["counts"]["engaged"] == 1
    assert [e["number"] for e in sam.get(f"{base}&status=engaged").json()["engagements"]] == [
        "ENG-0001"
    ]
    assert [e["number"] for e in sam.get(f"{base}&staff=me").json()["engagements"]] == ["ENG-0001"]
    assert [
        e["number"]
        for e in sam.get(f"{base}&service={w.bookkeeping.public_id}").json()["engagements"]
    ] == ["ENG-0002"]
    assert [
        e["number"] for e in sam.get(f"{base}&due_before=2027-02-01").json()["engagements"]
    ] == ["ENG-0002"]
    assert sam.get(f"{base}&q=maple").json()["count"] == 2
    patched = sam.patch(
        f"{API}/engagements/{first}", {"title": "Year-end 2026"}, content_type="application/json"
    )
    assert patched.status_code == 200 and patched.json()["title"] == "Year-end 2026"


def test_practice_and_tenant_sweeps(w: EngagementWorld) -> None:
    from tests.workspace_helpers import client_org, practice, user

    sam = _browser(w.sam)
    mine = _create(w, sam).json()["id"]
    rival_admin = user("boss@rival.ca")
    rival = practice("Rival LLP", rival_admin)
    rival_client = client_org(rival, "Rival client")
    service = catalogue.create_service(
        rival,
        name="X",
        code="R-1",
        billing_type="one_off",
        default_tax_code="sales.out_of_scope",
        price="1",
    ).service
    theirs = create_engagement(rival, rival_client, user=rival_admin, lines=[LineInput(service)])
    my_service = w.year_end
    my_price = (
        my_service.prices.model.objects.for_practice(w.firm).filter(service=my_service).first()
    )
    their_price = service.prices.model.objects.for_practice(rival).filter(service=service).first()
    letter = EngagementLetter._base_manager.first()
    from numo9.practice.models import EngagementView

    my_view = EngagementView(practice=w.firm, user=w.admin_user, name="Mine")
    my_view.save()
    their_view = EngagementView(practice=rival, user=rival_admin, name="Theirs")
    their_view.save()
    problems = sweep(
        _browser(w.admin_user),
        str(w.firm.public_id),
        str(rival.public_id),
        {
            "engagement_id": (mine, theirs.public_id),
            "service_id": (my_service.public_id, service.public_id),
            "price_id": (my_price.public_id, their_price.public_id),  # type: ignore[union-attr]
            "org": (w.maple.public_id, rival_client.public_id),
            "letter_id": (getattr(letter, "public_id", mine), mine),
            "view_id": (my_view.public_id, their_view.public_id),
        },
    )
    # Document request routes (O-03) are swept by test_practice_requests_api.py, task routes (O-06)
    # by test_practice_tasks_api.py, with their ids.
    assert [
        p
        for p in problems
        if "/o/" not in p and "document-request" not in p and "practice/tasks" not in p
    ] == []
    results = run_sweep(urlconf="tests.practice_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    assert any(r.kind == "scoped" for r in results)


def test_saved_views_are_personal_and_stored_on_the_server(w: EngagementWorld) -> None:
    sam, kim = _browser(w.sam), _browser(w.kim)
    url = f"{API}/engagements/views?practice={w.firm.public_id}"
    body = {"name": "My year-ends", "filters": {"status": ["engaged"], "staff": "me", "evil": 1}}
    saved = sam.post(url, body, content_type="application/json")
    assert saved.status_code == 201
    assert saved.json()["filters"] == {"status": ["engaged"], "staff": "me"}
    again = sam.post(url, {**body, "filters": {"q": "maple"}}, content_type="application/json")
    assert again.json()["id"] == saved.json()["id"]  # same name: replaced
    assert [v["name"] for v in _browser(w.sam).get(url).json()["views"]] == ["My year-ends"]
    assert kim.get(url).json()["views"] == []  # personal
    assert kim.delete(f"{API}/engagements/views/{saved.json()['id']}").status_code == 404
    assert sam.delete(f"{API}/engagements/views/{saved.json()['id']}").status_code == 204


def test_cancelling_a_billed_engagement_needs_the_credit_note_decision(w: EngagementWorld) -> None:
    from numo9.practice.billing import bill
    from numo9.practice.models import Engagement
    from numo9.practice.states import transition

    sam, admin = _browser(w.sam), _browser(w.admin_user)
    eid = _create(w, sam).json()["id"]
    engagement = Engagement.objects.for_practice(w.firm).get(public_id=eid)
    transition(engagement, "engaged", user=w.sam, reason="Paper letter")
    for status in ("in_progress", "in_review", "completed"):
        transition(engagement, status, user=w.sam)
    bill(engagement, user=w.admin_user)
    detail = sam.get(f"{API}/engagements/{eid}").json()
    assert detail["invoice"]["organisation"] == str(w.books.public_id)
    url = f"{API}/engagements/{eid}/transition"
    refused = _post(admin, url, {"to": "cancelled", "reason": "Client left"})
    assert refused.status_code == 409
    assert refused.json()["code"] == "practice.engagement.credit_note_decision"
    done = _post(
        admin, url, {"to": "cancelled", "reason": "Client left", "meta": {"credit_note": "issue"}}
    )
    assert done.status_code == 200 and done.json()["status"] == "cancelled"
    assert done.json()["activity"][0]["reason"] == "Client left"
