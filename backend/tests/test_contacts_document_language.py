"""X-02-T23 — Contact.document_language (en-CA / fr-CA / bilingual) and email_language.

Acceptance: a new Quebec contact defaults to French when the organisation's toggle is on; the
field is editable through the API; the change is in the audit log; the editor gets the resolved
language and a Quebec suggestion.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .test_contacts_api import _client, url

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Bakery Inc.")


def _address(province: str, city: str) -> dict[str, str]:
    return {"kind": "billing", "line1": "1 rue Principale", "city": city, "province": province}


def _create(browser: Client, org: Organisation, province: str = "QC", **body: Any) -> Any:
    payload = {
        "display_name": "Boulangerie Laval",
        "roles": ["customer"],
        "addresses": [_address(province, "Laval" if province == "QC" else "Toronto")],
        **body,
    }
    return browser.post(url(org), payload, content_type="application/json")


def test_new_quebec_contact_defaults_to_french_and_is_audited(org: Organisation) -> None:
    browser = _client(org)
    created = _create(browser, org)
    assert created.status_code == 201, created.json()
    body = created.json()
    assert body["document_language"] == "fr-ca"
    assert body["document_language_effective"] == {"primary": "fr-ca", "source": "contact"}
    assert body["email_language"] == "" and body["email_language_effective"] == "fr-ca"
    assert body["language"] == "fr-ca"  # older readers follow
    with org_context(org):
        events = AuditEvent.objects.filter(organisation=org, object_type__icontains="contact")
        changed = [e.changes for e in events if "document_language" in (e.changes or {})]
    assert changed, "document language change is audited"


def test_toggle_off_or_outside_quebec_keeps_the_choice_empty(org: Organisation) -> None:
    browser = _client(org)
    ontario = _create(browser, org, province="ON").json()
    assert ontario["document_language"] == ""
    assert ontario["document_language_effective"] == {"primary": "en-ca", "source": "organisation"}
    org.qc_contacts_default_fr = False
    org.save()
    quebec = _create(browser, org, display_name="Fromagerie Gatineau").json()
    assert quebec["document_language"] == ""
    assert quebec["document_language_effective"]["primary"] == "en-ca"
    assert quebec["document_language_suggestion"] == "fr-ca"  # the editor's hint


def test_field_is_editable_bilingual_and_email_override(org: Organisation) -> None:
    browser = _client(org)
    contact = _create(browser, org).json()
    edited = browser.patch(
        url(org, f"/{contact['id']}"),
        {"document_language": "bilingual", "email_language": "en-ca"},
        content_type="application/json",
    )
    assert edited.status_code == 200, edited.json()
    body = edited.json()
    assert body["document_language"] == "bilingual"
    assert body["document_language_effective"] == {
        "primary": "en-ca",
        "secondary": "fr-ca",
        "source": "contact",
    }
    assert body["email_language_effective"] == "en-ca"
    assert body["document_language_suggestion"] == ""
    english = browser.patch(
        url(org, f"/{contact['id']}"),
        {"document_language": "en-ca"},
        content_type="application/json",
    ).json()
    assert english["document_language_suggestion"] == "fr-ca"  # Quebec address, English docs


def test_invalid_values_are_refused(org: Organisation) -> None:
    browser = _client(org)
    refused = _create(browser, org, document_language="es-mx")
    assert refused.status_code == 400
    assert "document_language" in refused.json()
    assert _create(browser, org, email_language="bilingual").status_code == 400


def test_legacy_language_field_is_the_document_choice(org: Organisation) -> None:
    browser = _client(org)
    body = _create(browser, org, province="ON", language="fr-CA").json()
    assert body["document_language"] == "fr-ca"
    with org_context(org):
        contact = Contact.objects.get(public_id=body["id"])
        assert contact.document_locales().primary == "fr-ca"
        assert contact.email_locale() == "fr-ca"
