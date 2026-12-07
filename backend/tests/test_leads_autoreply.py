"""Q-02-T05 — auto-reply to the visitor, EN / FR templates.

Acceptance: auto-reply sent once — one email to the visitor per lead, in their language, never a
second (retried hook, second worker), never for a honeypot hit.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core import mail
from django.test import override_settings

from numo9.leads import autoreply
from numo9.leads.models import Lead
from numo9.notifications.models import EmailMessage
from numo9.notifications.templating import LANGUAGES, render_email
from tests.leads_helpers import contact_body, make_lead, submit

pytestmark = pytest.mark.django_db

TYPES = ("contact", "demo", "partner", "newsletter")


def _to_visitor(address: str = "dana@mapleleafcpa.ca") -> list[Any]:
    return [m for m in mail.outbox if m.to == [address]]


@override_settings(
    NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca", NUMO9_LEADS_REPLY_TO="hello@numo9.ca"
)
def test_auto_reply_sent_once_in_english(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        assert submit(contact_body()).status_code == 202
    [reply] = _to_visitor()
    assert reply.subject == "We received your message — Numo9"
    assert reply.body.startswith("Hello Dana Lee,")
    assert "reply within one business day" in reply.body
    assert reply.reply_to == ["hello@numo9.ca"]
    lead = Lead.objects.get()
    assert lead.auto_reply_sent_at is not None
    with django_capture_on_commit_callbacks(execute=True):
        assert autoreply.send_auto_reply(lead) is False
    assert len(_to_visitor()) == 1
    assert EmailMessage._base_manager.filter(kind=autoreply.KIND).count() == 1
    assert [m.to for m in mail.outbox if m.to != ["dana@mapleleafcpa.ca"]] == [["inbox@numo9.ca"]]


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca", NUMO9_WEBSITE_URL="https://numo9.ca")
def test_french_demo_auto_reply(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        submit(
            contact_body(
                type="demo",
                company="Boulangerie Bouleau",
                province="QC",
                preferred_time="afternoon",
                locale="fr-ca",
            )
        )
    [reply] = _to_visitor()
    assert reply.subject == "Nous avons reçu votre demande de démonstration — Numo9"
    assert reply.body.startswith("Bonjour Dana Lee,")
    assert "(après-midi, heure de l’Est)" in reply.body
    assert "https://numo9.ca/fr/demo" in reply.body
    html = str(reply.alternatives[0][0])
    assert "Ouvrir la démo instantanée" in html


@override_settings(NUMO9_LEADS_NOTIFY_EMAILS="inbox@numo9.ca")
def test_newsletter_confirmation_and_honeypot_never_answered(
    django_capture_on_commit_callbacks: Any, mail_worker: list[Any]
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        submit({"type": "newsletter", "email": "alex@example.ca", "consent_newsletter": True})
        submit(contact_body(email="bot@example.ca", website="x"))
    [reply] = _to_visitor("alex@example.ca")
    assert reply.subject == "You're subscribed to the Numo9 newsletter"
    assert reply.body.startswith("Hello,")
    assert "unsubscribe" in reply.body
    assert _to_visitor("bot@example.ca") == []


def test_anonymised_lead_gets_nothing() -> None:
    lead = make_lead(email="", name="", anonymised_at="2026-01-01T00:00:00Z")
    assert autoreply.send_auto_reply(lead) is False


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("lead_type", TYPES)
def test_every_type_has_both_languages(lead_type: str, language: str) -> None:
    lead = make_lead(
        type=lead_type,
        locale=language,
        consent_newsletter=lead_type == "newsletter",
        consent_at="2026-01-01T00:00:00Z" if lead_type == "newsletter" else None,
        consent_text_version="2026-12-v1" if lead_type == "newsletter" else "",
    )
    rendered = render_email(autoreply.TEMPLATE, autoreply.context(lead), language=language)
    assert rendered.fallback is False
    assert rendered.subject and "Numo9" in rendered.subject
    assert ("Bonjour" if language == "fr-ca" else "Hello") in rendered.text
