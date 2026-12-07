"""Q-02-T08 — platform console leads list: filters, status, assignee, CSV export.

Acceptance: export equals list — for the same filters the CSV holds exactly the rows the list
shows (all pages), in the same order. Only Platform owner roles (``platform.leads.manage``) see
leads; status and assignee changes are audited.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.leads.models import Lead
from tests.leads_helpers import make_lead
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db
URL = "/api/v1/platform/leads"


def _owner() -> tuple[Client, User]:
    browser = staff("platform_owner")
    return browser, User.objects.get(email="platform_owner@numo9.ca")


@pytest.fixture
def leads() -> list[Lead]:
    rows = [
        make_lead(
            type="demo",
            name="Sam Roy",
            email="sam@birchlane.ca",
            company="Birch Lane",
            province="QC",
            utm_source="google",
            utm_medium="cpc",
        ),
        make_lead(
            type="contact",
            name="Dana Lee",
            email="dana@mapleleafcpa.ca",
            company="Maple Leaf CPA",
            province="ON",
        ),
        make_lead(
            type="partner",
            name="Priya Nair",
            email="priya@nairco.ca",
            company="Nair & Co.",
            province="BC",
            referral_code="CPA-BC",
            status="qualified",
        ),
        make_lead(
            type="contact",
            name="Élise Côté",
            email="elise@example.ca",
            company="=cmd()",
            province="",
        ),
    ]
    for i, lead in enumerate(rows):  # received a day apart, the first one oldest
        Lead.objects.filter(pk=lead.pk).update(
            created_at=timezone.now() - dt.timedelta(days=len(rows) - i)
        )
    return rows


def _csv(response: Any) -> list[dict[str, str]]:
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    return list(csv.DictReader(io.StringIO(response.content.decode())))


def test_only_platform_owners_see_leads(leads: list[Lead]) -> None:
    for role in ("platform_support", "content_editor"):
        browser = staff(role)
        assert browser.get(URL).status_code == 403, role
        assert browser.get(f"{URL}/export").status_code == 403, role
    owner, _ = _owner()
    body = owner.get(URL).json()
    assert body["count"] == 4
    assert [r["name"] for r in body["results"]] == [
        "Élise Côté",
        "Priya Nair",
        "Dana Lee",
        "Sam Roy",
    ]
    assert body["results"][3]["source"] == "google / cpc"
    me = owner.get("/api/v1/platform/me").json()
    assert "platform.leads.manage" in me["permissions"]


@pytest.mark.parametrize(
    ("query", "names"),
    [
        ("", ["Élise Côté", "Priya Nair", "Dana Lee", "Sam Roy"]),
        ("?type=contact", ["Élise Côté", "Dana Lee"]),
        ("?type=contact&type=demo", ["Élise Côté", "Dana Lee", "Sam Roy"]),
        ("?status=qualified", ["Priya Nair"]),
        ("?province=QC&province=none", ["Élise Côté", "Sam Roy"]),
        ("?q=cote", ["Élise Côté"]),
        ("?q=MAPLE", ["Dana Lee"]),
        ("?q=nairco.ca", ["Priya Nair"]),
        ("?assigned=none&type=partner", ["Priya Nair"]),
    ],
)
def test_filters_and_export_equals_list(leads: list[Lead], query: str, names: list[str]) -> None:
    owner, _ = _owner()
    listed = owner.get(f"{URL}{query}").json()["results"]
    assert [r["name"] for r in listed] == names
    exported = _csv(owner.get(f"{URL}/export{query}"))
    assert [r["id"] for r in exported] == [r["id"] for r in listed]
    assert [r["name"] for r in exported] == names


def test_export_equals_every_page_of_the_list(leads: list[Lead]) -> None:
    owner, _ = _owner()
    page1 = owner.get(f"{URL}?page_size=3").json()
    page2 = owner.get(f"{URL}?page_size=3&page=2").json()
    assert (page1["count"], page1["pages"]) == (4, 2)
    ids = [r["id"] for r in page1["results"] + page2["results"]]
    exported = _csv(owner.get(f"{URL}/export?page_size=3"))
    assert [r["id"] for r in exported] == ids
    first = exported[-1]
    assert (first["type"], first["province"], first["utm_source"], first["source"]) == (
        "demo",
        "QC",
        "google",
        "google / cpc",
    )
    assert exported[0]["company"] == "'=cmd()"  # spreadsheet formula neutralised
    event = AuditEvent._base_manager.filter(action="leads.lead.exported").last()
    assert event is not None and event.meta["rows"] == 4


def test_bad_filters_are_named(leads: list[Lead]) -> None:
    owner, _ = _owner()
    for query, field in (
        ("?type=fax", "type"),
        ("?status=done", "status"),
        ("?province=XX", "province"),
        ("?assigned=bob", "assigned"),
        ("?received_from=yesterday", "received_from"),
        ("?page_size=500", "page_size"),
    ):
        response = owner.get(f"{URL}{query}")
        assert response.status_code == 400, query
        assert response.json()["code"] == "platform.bad_filter"
        assert response.json()["field"] == field


def test_status_and_assignee_changes_are_audited(leads: list[Lead]) -> None:
    owner, me = _owner()
    support = User.objects.create_user(email="s@numo9.ca", password=None, name="S")
    lead = leads[0]
    url = f"{URL}/{lead.public_id}"
    assignees = owner.get(f"{URL}/assignees").json()
    assert [a["email"] for a in assignees] == ["platform_owner@numo9.ca"]
    response = owner.patch(
        url, {"status": "contacted", "assigned_to": str(me.public_id)}, "application/json"
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "contacted"
    assert body["assigned_to"]["email"] == "platform_owner@numo9.ca"
    event = AuditEvent._base_manager.get(action="leads.lead.updated")
    assert event.changes == {
        "status": ["new", "contacted"],
        "assigned_to": ["", str(me.public_id)],
    }
    assert [r["name"] for r in owner.get(f"{URL}?assigned=me").json()["results"]] == ["Sam Roy"]
    refused = owner.patch(url, {"assigned_to": str(support.public_id)}, "application/json")
    assert refused.status_code == 400
    assert refused.json()["assigned_to"][0]
    assert owner.patch(url, {"status": "archived"}, "application/json").status_code == 400
    cleared = owner.patch(url, {"assigned_to": None}, "application/json").json()
    assert cleared["assigned_to"] is None
    assert owner.patch(url, {"status": "contacted"}, "application/json").status_code == 200
    assert AuditEvent._base_manager.filter(action="leads.lead.updated").count() == 2  # no-op
    missing = owner.patch(f"{URL}/00000000-0000-0000-0000-000000000000", {}, "application/json")
    assert missing.status_code == 404
    support_client = staff("platform_support")
    assert support_client.patch(url, {"status": "won"}, "application/json").status_code == 403
