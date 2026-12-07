"""X-02-T40 — French email templates (MJML): every email Numo9 sends exists in Canadian French.

Checked:

- every template folder under ``templates/email/`` has French subject, text and MJML parts;
- each French part uses the same variables and tags as the English one;
- each renders with no English fallback and no template syntax left;
- French typography holds: a no-break space before ":" and inside « », ’ apostrophes;
- the emails in the deliverable's list map to a template. Their French wording is checked:
  invoice, revised invoice, quote, credit note, statement, reminders before and after the due
  date, receipt, PO, remittance advice, payment failed, trial 7/3/1, dunning 3/5/7,
  invitations, 2FA, password reset, tax-payment confirmation (notification email) and payroll
  ready (pay stub);
- the allauth security emails (2FA, email changed, password set) use Numo9's Canadian French
  (« courriel »), not the package's European French (« e-mail »).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from django.template.loader import render_to_string
from django.utils import translation

from numo9.notifications.templating import NUMO9, render_email

pytestmark = pytest.mark.django_db
ROOT = Path(__file__).resolve().parents[1] / "numo9"
TEMPLATES = sorted(
    {path.parent.name for path in ROOT.glob("*/templates/email/*/subject.en-ca.txt")}
)
PARTS = (("subject", "txt"), ("body", "txt"), ("body.html", "mjml"))
VARIABLE = re.compile(r"\{\{\s*([\w]+)")
TAG = re.compile(r"\{%\s*(\w+)")


def folder(name: str) -> Path:
    return next(ROOT.glob(f"*/templates/email/{name}"))


def sample(name: str) -> dict[str, Any]:
    """A value for every variable the English templates use ("1" also turns every {% if %} on)."""
    names: set[str] = set()
    for part, ext in PARTS:
        names |= set(VARIABLE.findall((folder(name) / f"{part}.en-ca.{ext}").read_text()))
    return dict.fromkeys(names, "1")


def literal(text: str) -> str:
    """The French words of a rendered email: no URLs, no times like 23:59."""
    return re.sub(r"https?://\S+", "", text)


@pytest.mark.parametrize("name", TEMPLATES)
def test_french_parts_match_the_english(name: str) -> None:
    for part, ext in PARTS:
        english = (folder(name) / f"{part}.en-ca.{ext}").read_text()
        french = (folder(name) / f"{part}.fr-ca.{ext}").read_text()
        assert set(VARIABLE.findall(french)) == set(VARIABLE.findall(english)), (name, part)
        assert sorted(TAG.findall(french)) == sorted(TAG.findall(english)), (name, part)


@pytest.mark.parametrize("name", TEMPLATES)
def test_french_renders_with_house_typography(name: str) -> None:
    email = render_email(name, sample(name), language="fr-ca", brand=NUMO9)
    assert email.language == "fr-ca" and email.fallback is False
    for text in (email.subject, email.text):
        assert "{{" not in text and "{%" not in text
        words = literal(text)
        assert "'" not in words, (name, text)
        assert not re.search("[^\u00a0\u202f\n]:(?!\\d)", words), (name, text)
        assert not re.search("«[^\u00a0\u202f]|[^\u00a0\u202f]»", words), (name, text)


EXPECTED = {
    "invoice": "Facture",
    "quote": "Soumission",
    "credit_note": "Note de crédit",
    "statement": "État de compte",
    "invoice_reminder_before_due": "Rappel",
    "invoice_reminder_due": "payable aujourd’hui",
    "invoice_reminder_overdue": "en retard",
    "invoice_reminder_final": "Dernier rappel",
    "payment_receipt": "Reçu",
    "purchase_order": "Bon de commande",
    "remittance_advice": "Avis de paiement",
    "pad_failed": "n’a pas abouti",
    "trial_reminder": "essai",
    "dunning": "paiement",
    "invitation": "invitation",
    "notification": "Ouvrir dans Numo9",  # tax-payment confirmation and other notifications
    "pay_stub": "talon de paie",  # payroll ready
}


@pytest.mark.parametrize(("name", "words"), sorted(EXPECTED.items()))
def test_deliverable_emails_are_french(name: str, words: str) -> None:
    assert name in TEMPLATES
    email = render_email(name, sample(name), language="fr-ca", brand=NUMO9)
    assert words.casefold() in (email.subject + email.text).casefold(), email.text


def test_revised_invoice_says_so() -> None:
    context = {**sample("invoice"), "number": "INV-0042", "revision": "2"}
    french = render_email("invoice", context, language="fr-ca", brand=NUMO9)
    assert french.subject.startswith("Facture révisée INV-0042")
    assert "révision 2" in french.text and "remplace la version" in french.text
    english = render_email("invoice", context, language="en-ca", brand=NUMO9)
    assert english.subject.startswith("Revised invoice INV-0042")
    original = render_email("invoice", {**context, "revision": ""}, language="fr-ca", brand=NUMO9)
    assert original.subject.startswith("Facture INV-0042")


@pytest.mark.parametrize("days", [7, 3, 1])
def test_trial_reminders(days: int) -> None:
    context = {"organisation": "Érablière", "days_left": days, "ends_on": "7 déc.", "link": "x"}
    email = render_email("trial_reminder", context, language="fr-ca", brand=NUMO9)
    assert f"{days} jour" in email.subject


@pytest.mark.parametrize("day", [3, 5, 7])
def test_dunning_steps(day: int) -> None:
    context = {**sample("dunning"), "day": day}
    email = render_email("dunning", context, language="fr-ca", brand=NUMO9)
    assert ("lecture seule" in email.subject) == (day >= 7)


SECURITY = (
    "mfa/email/totp_activated",
    "mfa/email/totp_deactivated",
    "mfa/email/recovery_codes_generated",
    "account/email/email_changed",
    "account/email/email_deleted",
    "account/email/password_set",
    "account/email/password_changed",
    "account/email/password_reset_key",
)


@pytest.mark.parametrize("template", SECURITY)
def test_security_emails_in_canadian_french(template: str) -> None:
    context = {
        "current_site": {"domain": "app.numo9.ca"},
        "from_email": "a@refined.ca",
        "to_email": "b@refined.ca",
        "deleted_email": "c@refined.ca",
        "ip": "203.0.113.7",
        "user_agent": "Firefox",
        "timestamp": "7 déc. 2026",
        "password_reset_url": "https://app.numo9.ca/reset/x",
    }
    with translation.override("fr-ca"):
        subject = render_to_string(f"{template}_subject.txt", context)
        message = render_to_string(f"{template}_message.txt", context)
    text = subject + message
    assert "Numo9" in message
    for european in ("E-mail", "e-mail", "email ", "Veuillez"):
        assert european not in literal(text), (template, text)
    assert "'" not in literal(text), (template, text)
