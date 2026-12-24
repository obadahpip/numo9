"""PATCH /api/v1/me {locale} — the top-bar language switcher's API (X-01-T11, ADR-0021)."""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent

pytestmark = pytest.mark.django_db
ME = "/api/v1/me"


def signed_in() -> tuple[APIClient, User]:
    user = User.objects.create_user(f"{uuid.uuid4().hex[:8]}@example.ca", name="Élise Tremblay")
    client = APIClient()
    client.force_login(user)
    return client, user


def test_switch_to_french_saves_the_profile_sets_the_cookie_and_answers_in_french() -> None:
    client, user = signed_in()
    assert client.get(ME).json() == {
        "email": user.email,
        "name": "Élise Tremblay",
        "locale": "en-ca",
        "time_format": "12h",
        "platform": False,
        "two_factor_setup_required": False,
    }
    response = client.patch(ME, {"locale": "fr-CA"}, format="json")
    assert response.status_code == 200
    assert response.json()["locale"] == "fr-ca"
    assert response["Content-Language"] == "fr-ca"
    assert response.cookies["numo9_locale"].value == "fr-CA"
    user.refresh_from_db()
    assert user.locale == "fr-ca"
    event = AuditEvent.objects.unscoped(reason="test").get(action="accounts.user.language_changed")
    assert event.changes == {"locale": ["en-ca", "fr-ca"]}
    # Errors now come back in French.
    invalid = client.patch(ME, {"locale": "de-DE"}, format="json")
    assert invalid.status_code == 400
    assert "locale" in invalid.json()
    assert invalid["Content-Language"] == "fr-ca"


def test_cookie_follows_the_new_profile_even_when_the_browser_already_sent_it() -> None:
    client, _user = signed_in()
    client.cookies["numo9_locale"] = "fr-CA"  # the switcher wrote the cookie first
    response = client.patch(ME, {"locale": "fr-ca"}, format="json")
    assert response.status_code == 200
    assert "numo9_locale" not in response.cookies  # already right: not rewritten to English


def test_time_format_and_no_op_patch() -> None:
    client, user = signed_in()
    assert client.patch(ME, {"time_format": "24h"}, format="json").json()["time_format"] == "24h"
    client.patch(ME, {"time_format": "24h"}, format="json")
    assert (
        AuditEvent.objects.unscoped(reason="test")
        .filter(action="accounts.user.language_changed")
        .count()
        == 1
    )
    assert client.patch(ME, {"time_format": "36h"}, format="json").status_code == 400
    user.refresh_from_db()
    assert user.time_format == "24h"


@pytest.mark.parametrize("value", ["ar", "fr-CA'; --", "", None, 42])
def test_only_the_two_locales_are_accepted(value: object) -> None:
    client, user = signed_in()
    assert client.patch(ME, {"locale": value}, format="json").status_code == 400
    user.refresh_from_db()
    assert user.locale == "en-ca"


def test_signed_out_is_refused() -> None:
    assert APIClient().patch(ME, {"locale": "fr-ca"}, format="json").status_code in (401, 403)
