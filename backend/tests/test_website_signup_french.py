"""X-03-T10 — French sign-up funnels: the accountant and organisation-trial funnels of the French
site send ``locale=fr-ca`` to account creation; the demo request keeps the visitor's language.

The new user is French (profile, verification email); a trial organisation created from the
French funnel defaults to French for its interface and documents; the first app request after
sign-in answers in French even when the browser asks for English (the user's choice wins).
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.core import mail
from django.test import Client
from rest_framework.test import APIClient

from numo9.accounts.models import Locale, User
from numo9.leads.models import Lead
from numo9.tenancy.models import OrganisationMember, PracticeMember
from tests.leads_helpers import submit

pytestmark = pytest.mark.django_db

API = "/_allauth/browser/v1"
PASSWORD = "correct horse battery 42"  # noqa: S105 — test credential


def signup(body: dict[str, Any]) -> Any:
    return Client().post(f"{API}/auth/signup", json.dumps(body), content_type="application/json")


def test_french_accountant_funnel_creates_a_french_user() -> None:
    response = signup(
        {
            "path": "accountant",
            "name": "Élise Tremblay",
            "email": "elise@cabinet.ca",
            "password": PASSWORD,
            "practice_name": "Cabinet Tremblay CPA",
            "province": "QC",
            "locale": "fr-ca",
        }
    )
    assert response.status_code == 401, response.json()  # verify email next
    user = User.objects.get(email="elise@cabinet.ca")
    assert user.locale == Locale.FR_CA
    assert PracticeMember.objects.get(user=user).practice.name == "Cabinet Tremblay CPA"
    [verification] = mail.outbox
    assert verification.subject == "Numo9 · Vérifiez votre adresse courriel"


def test_french_trial_funnel_creates_a_french_user_and_organisation() -> None:
    response = signup(
        {
            "path": "organisation",
            "name": "Sam Roy",
            "email": "sam@boulangerie.ca",
            "password": PASSWORD,
            "organisation_name": "Boulangerie Laval inc.",
            "province": "QC",
            "locale": "fr-ca",
        }
    )
    assert response.status_code == 401, response.json()
    user = User.objects.get(email="sam@boulangerie.ca")
    assert user.locale == Locale.FR_CA
    organisation = OrganisationMember.objects.get(user=user).organisation
    assert organisation.locale == Locale.FR_CA
    assert organisation.default_ui_locale == Locale.FR_CA
    assert organisation.default_document_locale == Locale.FR_CA
    # first app screen in French: the user's language wins over an English browser
    client = APIClient()
    client.force_login(user)
    first = client.get("/api/v1/me/organisations", HTTP_ACCEPT_LANGUAGE="en-CA")
    assert first.status_code == 200
    assert first["Content-Language"] == "fr-ca"


def test_english_funnel_keeps_english_defaults() -> None:
    signup(
        {
            "path": "organisation",
            "name": "Dana Lee",
            "email": "dana@maple.ca",
            "password": PASSWORD,
            "organisation_name": "Maple Interiors Inc.",
            "province": "ON",
            "locale": "en-ca",
        }
    )
    user = User.objects.get(email="dana@maple.ca")
    organisation = OrganisationMember.objects.get(user=user).organisation
    assert (user.locale, organisation.default_ui_locale, organisation.default_document_locale) == (
        Locale.EN_CA,
        Locale.EN_CA,
        Locale.EN_CA,
    )


def test_french_demo_request_keeps_the_visitors_language() -> None:
    response = submit(
        {
            "type": "demo",
            "name": "Élise Tremblay",
            "email": "elise@cabinet.ca",
            "company": "Cabinet Tremblay CPA",
            "province": "QC",
            "preferred_time": "morning",
            "locale": "fr-CA",  # what the French demo page sends
            "website": "",
        }
    )
    assert response.status_code in (200, 201, 202), response.content
    assert Lead.objects.get(email="elise@cabinet.ca").locale == Locale.FR_CA
