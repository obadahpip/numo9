"""Q-02-T10 — deliverable acceptance: leads stored and notified.

Every form of the website (contact, guided demo, accountant partnership, newsletter) sent to the
public endpoint with a first-touch source → one ``Lead`` with that source and its consent record,
the routed team emailed once, the visitor answered once in their language, the lead listed in
Console → Leads and in its CSV export; a bot (honeypot) leaves no trace.
"""

from __future__ import annotations

import csv
import io
from typing import Any

import pytest
from django.core import mail
from django.test import override_settings

from numo9.leads.models import Lead, LeadRoutingRule
from tests.leads_helpers import submit
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db

SOURCE = {"utm_source": "newsletter", "utm_medium": "email", "landing_path": "/fr/tarifs"}

FORMS: list[dict[str, Any]] = [
    {"type": "contact", "name": "Dana Lee", "email": "dana@mapleleafcpa.ca", "message": "Hi"},
    {
        "type": "demo",
        "name": "Sam Roy",
        "email": "sam@birchlane.ca",
        "company": "Birch Lane Bakery Ltd.",
        "province": "QC",
        "preferred_time": "morning",
        "locale": "fr-ca",
    },
    {
        "type": "partner",
        "name": "Priya Nair",
        "email": "priya@nairco.ca",
        "company": "Nair & Co.",
        "province": "BC",
        "client_count": "25-100",
    },
    {
        "type": "newsletter",
        "email": "alex@example.ca",
        "consent_newsletter": True,
        "consent_text_version": "2026-12-v1",
    },
]


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="owner@numo9.ca")
def test_leads_stored_and_notified(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    LeadRoutingRule.objects.create(
        name="Partners", type="partner", recipients=["partners@numo9.ca"]
    )
    with django_capture_on_commit_callbacks(execute=True):
        for i, form in enumerate(FORMS):
            response = submit({**form, **SOURCE, "website": ""}, ip=f"198.51.100.{i + 1}")
            assert response.status_code == 202, response.content
        assert submit({**FORMS[0], "website": "spam"}).status_code == 202  # a bot
    assert Lead.objects.count() == 4  # the bot left nothing
    for form in FORMS:
        lead = Lead.objects.get(type=form["type"])
        assert lead.email == form["email"]
        assert (lead.utm_source, lead.utm_medium, lead.landing_path) == (
            "newsletter",
            "email",
            "/fr/tarifs",
        )
        assert lead.notified_at is not None and lead.auto_reply_sent_at is not None
    newsletter = Lead.objects.get(type="newsletter")
    assert newsletter.consent_newsletter and newsletter.consent_at is not None

    def to(address: str) -> list[Any]:
        return [m for m in mail.outbox if m.to == [address]]

    assert len(to("owner@numo9.ca")) == 3  # contact, demo, newsletter
    assert [m.subject for m in to("partners@numo9.ca")] == [
        "New accountant partnership lead: Priya Nair (Nair & Co.)"
    ]
    for form in FORMS:  # one auto-reply each
        assert len(to(form["email"])) == 1, form["type"]
    assert to("sam@birchlane.ca")[0].subject.startswith("Nous avons reçu")
    assert len(mail.outbox) == 8
    assert all(r.result == "sent" for r in mail_worker)

    owner = staff("platform_owner")
    listed = owner.get("/api/v1/platform/leads").json()
    assert listed["count"] == 4
    exported = list(
        csv.DictReader(io.StringIO(owner.get("/api/v1/platform/leads/export").content.decode()))
    )
    assert [r["id"] for r in exported] == [r["id"] for r in listed["results"]]
