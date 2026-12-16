"""Y-01-T15 — ``GET /api/v1/mobile/config``: supported versions, feature flags, links.

Acceptance: returns flags per organisation; a change of the minimum version is reflected without a
deploy. Also: open before sign-in (flags "on for everyone" only), the X-Client header gives
``update_required`` / ``update_available`` for that app, an organisation the person can't open is
ignored, the console's version policy needs ``platform.flags.manage``, is validated and audited.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.audit.models import AuditEvent
from numo9.mobile.client import is_older, parse_client, version_key
from numo9.platform.models import FeatureFlag
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import make_user
from tests.mobile_helpers import App, tokens
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db

CONFIG = "/api/v1/mobile/config"
RELEASE = "/api/v1/platform/mobile/release"


def _flag(name: str, everyone: bool | None, *orgs: Organisation) -> None:
    flag = FeatureFlag.objects.create(name=name, everyone=everyone)
    flag.organisations.set(orgs)
    flag.flush()


def _mine(flags: dict[str, bool]) -> dict[str, bool]:
    """The flags these tests created (migrations add others)."""
    return {name: on for name, on in flags.items() if name.startswith("mobile.")}


def test_open_before_sign_in_with_versions_links_and_global_flags() -> None:
    _flag("mobile.capture", True)
    _flag("mobile.payroll", None)
    response = Client().get(CONFIG, HTTP_X_CLIENT="numo9-mobile/1.0.0 (ios)")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["versions"]["ios"]["minimum"] == "1.0.0"
    assert body["versions"]["android"]["store_url"].startswith("https://play.google.com/")
    assert body["client"] == {
        "platform": "ios",
        "app_version": "1.0.0",
        "update_required": False,
        "update_available": False,
    }
    assert _mine(body["flags"]) == {"mobile.capture": True, "mobile.payroll": False}
    assert body["organisation"] is None
    assert set(body["urls"]) == {"support", "privacy", "terms", "status"}
    assert Client().get(CONFIG).json()["client"] is None


def test_flags_per_organisation_for_the_signed_in_person() -> None:
    dana = make_user()
    maple = Organisation.objects.create(name="Maple")
    birch = Organisation.objects.create(name="Birch")
    hidden = Organisation.objects.create(name="Not Dana's")
    for org in (maple, birch):
        OrganisationMember.objects.create(organisation=org, user=dana, role="owner")
    _flag("mobile.payroll", None, maple, hidden)
    app = App(tokens()["access_token"])

    def flags(org: Organisation) -> Any:
        return app.get(CONFIG, HTTP_X_NUMO9_ORG=str(org.public_id)).json()

    assert _mine(flags(maple)["flags"]) == {"mobile.payroll": True}
    assert flags(maple)["organisation"] == str(maple.public_id)
    assert _mine(flags(birch)["flags"]) == {"mobile.payroll": False}
    other = flags(hidden)  # an organisation Dana can't open is ignored, not revealed
    assert _mine(other["flags"]) == {"mobile.payroll": False} and other["organisation"] is None


def test_minimum_version_change_is_reflected_without_a_deploy() -> None:
    admin = staff("platform_owner")
    old_app: dict[str, Any] = {"HTTP_X_CLIENT": "numo9-mobile/1.0.0 (android)"}
    assert Client().get(CONFIG, **old_app).json()["client"]["update_required"] is False

    saved = admin.put(
        RELEASE,
        {"min_version_android": "1.2.0", "latest_version_android": "1.3.0"},
        content_type="application/json",
    )
    assert saved.status_code == 200, saved.content
    assert saved.json()["min_version_android"] == "1.2.0"
    assert saved.json()["min_version_ios"] == "1.0.0"  # still the setting

    status = Client().get(CONFIG, **old_app).json()["client"]
    assert status["update_required"] is True and status["update_available"] is True
    newer = Client().get(CONFIG, HTTP_X_CLIENT="numo9-mobile/1.2.0 (android)").json()["client"]
    assert newer["update_required"] is False and newer["update_available"] is True
    ios = Client().get(CONFIG, HTTP_X_CLIENT="numo9-mobile/1.0.0 (ios)").json()["client"]
    assert ios["update_required"] is False
    event = AuditEvent.platform_events.get(action="mobile.release_policy.updated")
    assert event.changes["min_version_android"] == ["", "1.2.0"]

    # Clearing the value goes back to the deployment's setting.
    admin.put(RELEASE, {"min_version_android": ""}, content_type="application/json")
    with override_settings(NUMO9_MOBILE_MIN_VERSION_ANDROID="1.1.0"):
        assert Client().get(CONFIG).json()["versions"]["android"]["minimum"] == "1.1.0"


def test_release_policy_needs_the_flags_permission_and_valid_versions() -> None:
    support = staff("platform_support")
    refused = support.put(RELEASE, {"min_version_ios": "2.0.0"}, content_type="application/json")
    assert refused.status_code in (403, 404)
    admin = staff("platform_owner")
    bad = admin.put(RELEASE, {"min_version_ios": "two"}, content_type="application/json")
    assert bad.status_code == 400 and "min_version_ios" in bad.json()
    assert admin.get(RELEASE).json()["min_version_ios"] == "1.0.0"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("numo9-mobile/1.0.0 (ios)", {"platform": "ios", "app_version": "1.0.0"}),
        (
            "numo9-mobile/2.10.3-beta.1 (Android)",
            {"platform": "android", "app_version": "2.10.3-beta.1"},
        ),
        ("numo9-web/1.0.0 (ios)", None),
        ("numo9-mobile/1.0.0", None),
        ("", None),
    ],
)
def test_parse_client(value: str, expected: dict[str, str] | None) -> None:
    assert parse_client(value) == expected


def test_versions_compare_numerically() -> None:
    assert version_key("1.10.0") > version_key("1.9.3")
    assert is_older("1.0.0", "1.0.1") and not is_older("1.0.1-beta", "1.0.1")
    assert not is_older("3.0.0", "")
