"""O-03-T12 — a request is made automatically when an engagement becomes engaged and one of its
services has a linked document request template.

Acceptance: one request per engagement (a replayed event creates nothing). Also: the request is
the template's items with due dates from the period start, tagged with the period end's tax year /
month, linked to the engagement and sent to the owner; no template → no request; no owner → a
draft; the services API sets and shows the link and refuses another practice's template.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.practice import autorequests, catalogue, events
from numo9.practice.docrequests import items_of
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import DocumentRequest, DocumentRequestTemplate
from numo9.practice.request_templates import seed_templates
from numo9.practice.states import transition
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: D(2026, 12, 6))
    world = EngagementWorld()
    seed_templates(world.firm)
    return world


def _template(w: EngagementWorld, key: str) -> DocumentRequestTemplate:
    return DocumentRequestTemplate._base_manager.get(practice=w.firm, seed_key=key)


def _engaged(w: EngagementWorld, organisation: Any, service: Any, user: Any) -> Any:
    engagement = create_engagement(
        w.firm,
        organisation,
        user=user,
        lines=[LineInput(service)],
        period_start=D(2026, 1, 1),
        period_end=D(2026, 12, 31),
        due_date=D(2027, 3, 31),
    )
    transition(engagement, "engaged", user=user, reason="Paper letter")
    return engagement


def test_one_request_per_engagement_from_the_services_template(w: EngagementWorld) -> None:
    assert autorequests.on_engaged in events.ENGAGED_HOOKS
    catalogue.update_service(w.year_end, request_template=_template(w, "year_end"))
    engagement = _engaged(w, w.maple, w.year_end, w.sam)
    [request] = DocumentRequest._base_manager.filter(engagement=engagement)
    assert request.source_key == f"engagement:{engagement.public_id}"
    assert request.status == "sent" and request.organisation == w.maple
    assert request.title == f"Year-end — {engagement.title}"
    assert (request.tax_year, request.period, request.due_date) == (2026, "2026-12", D(2027, 3, 31))
    rows = items_of(request)
    assert len(rows) == 7
    assert rows[0].label == "Bank statements for the last month of the year (every account)"
    assert rows[0].due_date == D(2026, 1, 15)  # period start + 14 days
    assert rows[0].label_fr.startswith("Relevés bancaires")
    # The same event again (a replay) or a direct call: still one request.
    events.on_transition(
        engagement,
        engagement.transitions.model._base_manager.filter(
            engagement=engagement, to_status="engaged"
        ).get(),
    )
    assert autorequests.create_for(engagement) is None
    assert DocumentRequest._base_manager.filter(engagement=engagement).count() == 1


def test_no_template_no_request_and_no_owner_draft(w: EngagementWorld) -> None:
    plain = _engaged(w, w.maple, w.bookkeeping, w.sam)
    assert not DocumentRequest._base_manager.filter(engagement=plain).exists()
    catalogue.update_service(w.bookkeeping, request_template=_template(w, "gst_hst_quarter"))
    orphan = _engaged(w, w.erable, w.bookkeeping, w.admin_user)  # Érable has no owner yet
    [request] = DocumentRequest._base_manager.filter(engagement=orphan)
    assert request.status == "draft" and len(items_of(request)) == 4


def test_services_api_links_a_template(w: EngagementWorld) -> None:
    from tests.workspace_helpers import practice, user

    admin = Client()
    admin.force_login(w.admin_user)
    url = f"/api/v1/practice/services/{w.year_end.public_id}"
    year_end = _template(w, "year_end")
    linked = admin.patch(
        url, {"request_template": str(year_end.public_id)}, content_type="application/json"
    )
    assert linked.status_code == 200 and linked.json()["request_template"] == str(
        year_end.public_id
    )
    rival = practice("Rival LLP", user("boss@rival.ca"))
    [theirs, *_] = seed_templates(rival)
    refused = admin.patch(
        url, {"request_template": str(theirs.public_id)}, content_type="application/json"
    )
    assert refused.status_code == 400 and refused.json()["code"] == "practice.template"
    cleared = admin.patch(url, {"request_template": None}, content_type="application/json")
    assert cleared.json()["request_template"] is None
