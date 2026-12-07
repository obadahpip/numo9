"""O-04-T12 — ``/api/v1/practice/deadlines`` (range; filters organisation / group / staff / type /
status) scoped to assignments. Acceptance: revoking an assignment removes that organisation's
entries from the very next request. Also: custom entries through the API (derived → 409), the
practice sweep over every route, OpenAPI."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.deadlines.custom import add_custom
from numo9.deadlines.engine import regenerate
from numo9.tax.registrations import create_registration
from numo9.tenancy.models import PracticeAssignment
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.practice_helpers import EngagementWorld
from tests.practice_sweep import sweep

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
URL = "/api/v1/practice/deadlines"


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


def _quarterly(org: Any) -> Any:
    reg = create_registration(
        org,
        type="rt",
        number="123456782RT0001",
        effective_from=day(2026, 1, 1),
        frequency="quarterly",
        today=day(2026, 6, 15),
    )
    regenerate(org, today=day(2026, 6, 15))
    return reg


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    from numo9.practice import catalogue

    monkeypatch.setattr(catalogue, "today", lambda: day(2026, 6, 1))
    world = EngagementWorld()
    _quarterly(world.maple)
    _quarterly(world.erable)
    return world


def _get(browser: Client, w: EngagementWorld, **params: Any) -> Any:
    query = {"practice": str(w.firm.public_id), "from": "2026-04-01", "to": "2026-12-31"}
    query.update(params)
    response = browser.get(URL, query)
    assert response.status_code == 200, response.content
    return response.json()


@freeze_time("2026-07-20 15:00:00")
def test_scoped_to_assignments_and_revocation_applies_on_the_next_request(
    w: EngagementWorld,
) -> None:
    sam = _browser(w.sam)  # accountant assigned to Maple & Pine only
    body = _get(sam, w)
    names = {d["organisation"]["name"] for d in body["deadlines"]}
    assert names == {"Maple & Pine Supply Co."}
    admin = _get(_browser(w.admin_user), w)  # the practice admin: every client served
    assert {d["organisation"]["name"] for d in admin["deadlines"]} >= {
        "Maple & Pine Supply Co.",
        "Érable Bakery Inc.",
    }
    row = next(d for d in body["deadlines"] if d["type"] == "gst_hst_return")
    assert row["status"] in ("overdue", "due_soon", "upcoming", "filed", "paid")
    q2 = next(
        d
        for d in body["deadlines"]
        if d["type"] == "gst_hst_return" and d["period_start"] == "2026-04-01"
    )
    assert (q2["due_date"], q2["status"], q2["due_at"]) == (
        "2026-07-31",
        "due_soon",
        "2026-07-31T23:59:59-04:00",
    )
    assert q2["risk"] == {"level": "none", "reasons": []}  # 11 days left
    assert q2["actions"]["open_return"].endswith("/tax/returns")
    assert q2["actions"]["pay"] is None  # a return, not a payment
    payment = next(
        d
        for d in body["deadlines"]
        if d["type"] == "gst_hst_payment" and d["period_start"] == "2026-04-01"
    )
    assert payment["actions"]["pay"] == f"/o/{w.maple.public_id}/tax/payments"
    q1 = next(
        d
        for d in body["deadlines"]
        if d["type"] == "gst_hst_return" and d["period_start"] == "2026-01-01"
    )
    assert q1["status"] == "overdue" and q1["risk"]["level"] == "high"
    assert body["counts"]["overdue"] >= 2

    PracticeAssignment.objects.filter(practice=w.firm, organisation=w.maple).update(active=False)
    assert _get(sam, w)["deadlines"] == []  # the very next request
    detail = sam.get(f"{URL}/{q1['id']}", {"practice": str(w.firm.public_id)})
    assert detail.status_code == 404


@freeze_time("2026-07-20 15:00:00")
def test_filters(w: EngagementWorld) -> None:
    admin = _browser(w.admin_user)
    by_org = _get(admin, w, organisation=str(w.erable.public_id))
    assert {d["organisation"]["id"] for d in by_org["deadlines"]} == {str(w.erable.public_id)}
    by_type = _get(admin, w, type="gst_hst_payment")
    assert {d["type"] for d in by_type["deadlines"]} == {"gst_hst_payment"}
    overdue = _get(admin, w, status="overdue")
    assert overdue["deadlines"] and {d["status"] for d in overdue["deadlines"]} == {"overdue"}
    soon = _get(admin, w, status=["due_soon", "upcoming"])
    assert {d["status"] for d in soon["deadlines"]} <= {"due_soon", "upcoming"}
    sams = _get(admin, w, staff=str(w.sam.public_id))  # what Sam serves
    assert {d["organisation"]["name"] for d in sams["deadlines"]} == {"Maple & Pine Supply Co."}
    narrow = _get(admin, w, **{"from": "2026-07-01", "to": "2026-07-31"})
    assert {d["due_date"][:7] for d in narrow["deadlines"]} == {"2026-07"}
    assert _get(admin, w, q="Érable")["count"] == by_org["count"]
    bad = admin.get(
        URL, {"practice": str(w.firm.public_id), "from": "2026-01-01", "to": "2027-12-31"}
    )
    assert bad.status_code == 400 and bad.json()["code"] == "deadlines.range"


@freeze_time("2026-07-20 15:00:00")
def test_custom_entries_through_the_api(w: EngagementWorld) -> None:
    sam = _browser(w.sam)
    practice = str(w.firm.public_id)
    created = sam.post(
        URL,
        {
            "practice": practice,
            "organisation": str(w.maple.public_id),
            "title": "Call Ana about T2 records",
            "due_date": "2026-08-03",
        },
        content_type="application/json",
    )
    assert created.status_code == 201, created.content
    entry = created.json()
    assert (entry["type"], entry["editable"], entry["due_date"]) == ("custom", True, "2026-08-03")
    changed = sam.patch(
        f"{URL}/{entry['id']}?practice={practice}",
        {"title": "Call Ana"},
        content_type="application/json",
    )
    assert changed.status_code == 200 and changed.json()["label"] == "Call Ana"
    refused = sam.post(
        URL,
        {
            "practice": practice,
            "organisation": str(w.erable.public_id),
            "title": "x",
            "due_date": "2026-08-03",
        },
        content_type="application/json",
    )
    assert refused.status_code == 400  # a client Sam doesn't work on
    derived = next(d for d in _get(sam, w)["deadlines"] if d["derived"])
    locked = sam.patch(
        f"{URL}/{derived['id']}?practice={practice}",
        {"title": "x"},
        content_type="application/json",
    )
    assert locked.status_code == 409 and locked.json()["code"] == "deadlines.derived_read_only"
    assert sam.delete(f"{URL}/{entry['id']}?practice={practice}").status_code == 204
    assert sam.get(f"{URL}/{entry['id']}", {"practice": practice}).status_code == 404
    kim = _browser(w.kim)  # an accountant without the client
    assert _get(kim, w)["deadlines"] == []


def test_practice_sweep_and_openapi(w: EngagementWorld) -> None:
    import yaml

    from tests.workspace_helpers import client_org, practice, user

    mine = add_custom(w.maple, title="Sweep me", due_date=day(2026, 8, 3))
    rival_admin = user("boss@rival.ca")
    rival = practice("Rival LLP", rival_admin)
    rival_client = client_org(rival, "Rival client")
    theirs = add_custom(rival_client, title="Theirs", due_date=day(2026, 8, 3))
    problems = sweep(
        _browser(w.admin_user),
        str(w.firm.public_id),
        str(rival.public_id),
        {
            "deadline_id": (mine.public_id, theirs.public_id),
            "org": (w.maple.public_id, rival_client.public_id),  # o/<org>/deadlines (O-04-T16)
        },
        apps=("numo9.deadlines.",),
    )
    assert problems == []
    paths = yaml.safe_load(_browser(w.sam).get("/api/schema/").content)["paths"]
    assert set(paths["/api/v1/practice/deadlines"]) >= {"get", "post"}
    assert set(paths["/api/v1/practice/deadlines/{deadline_id}"]) >= {"get", "patch", "delete"}
