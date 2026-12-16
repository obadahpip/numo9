"""Y-01-T14 — devices of the native app and the web app's session list.

Acceptance: a device registers and appears in the A-02 session list as "iPhone 15 · Numo9 1.0.0".
Also: registering is idempotent per device id (201, then 200 with the update), a push token is
only on one device, ``DELETE /mobile/devices/{id}`` signs the device out (its token 401 at once,
its refresh token refused), ending the device's row in the web session list does the same,
"sign out other sessions" covers app devices, another person's device can't be touched, and
registration and revocation are audited.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.mobile.auth import client_id
from numo9.mobile.models import MobileDevice
from tests.auth_helpers import API, login, make_user
from tests.mobile_helpers import DEVICES, IPHONE, App, signed_in_app, token_request, tokens

pytestmark = pytest.mark.django_db

NAME = "iPhone 15 · Numo9 1.0.0"


def _web(email: str = "dana@maple.ca") -> Client:
    browser = Client(HTTP_USER_AGENT="Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36")
    assert login(browser, email).status_code == 200
    return browser


def _sessions(browser: Client) -> list[dict[str, Any]]:
    response = browser.get(f"{API}/auth/sessions")
    assert response.status_code == 200
    rows: list[dict[str, Any]] = response.json()["data"]
    return rows


def test_register_is_idempotent_and_named_like_the_session_list() -> None:
    user = make_user()
    app, device = signed_in_app()
    assert device["name"] == NAME
    assert device["platform"] == "ios" and device["model"] == "iPhone 15"
    assert device["push_enabled"] is True and device["is_current"] is True

    again = app.post(DEVICES, {**IPHONE, "app_version": "1.0.1", "push_token": None})
    assert again.status_code == 200
    assert again.json()["id"] == device["id"]
    assert again.json()["name"] == "iPhone 15 · Numo9 1.0.1"
    assert again.json()["push_enabled"] is False
    assert MobileDevice.objects.filter(user=user).count() == 1
    assert AuditEvent.platform_events.filter(action="mobile.device.registered").count() == 1

    listed = app.get(DEVICES).json()["results"]
    assert [row["id"] for row in listed] == [device["id"]]


def test_device_appears_in_the_web_session_list_and_can_be_ended_there() -> None:
    make_user()
    app, device = signed_in_app()
    browser = _web()
    rows = _sessions(browser)
    mobile = [row for row in rows if row["kind"] == "mobile"]
    assert [row["device"] for row in mobile] == [NAME]
    row = mobile[0]
    assert row["id"] < 0 and row["is_current"] is False and row["device_id"] == device["id"]
    assert row["last_seen_at"] and row["created_at"]
    assert {r["kind"] for r in rows} == {"browser", "mobile"}

    ended = browser.delete(
        f"{API}/auth/sessions", {"sessions": [row["id"]]}, content_type="application/json"
    )
    assert ended.status_code == 200
    assert [r["kind"] for r in ended.json()["data"]] == ["browser"]
    assert MobileDevice.objects.get().revoked_at is not None
    assert app.get(DEVICES).status_code == 401  # the app is signed out at once
    assert AuditEvent.platform_events.filter(action="mobile.device.revoked").count() == 1


def test_sign_out_other_sessions_includes_app_devices() -> None:
    make_user()
    signed_in_app()
    laptop = _web()
    other_browser = _web()
    others = [row["id"] for row in _sessions(laptop) if not row["is_current"]]
    assert len(others) == 2  # the other browser and the iPhone
    ended = laptop.delete(
        f"{API}/auth/sessions", {"sessions": others}, content_type="application/json"
    )
    assert ended.status_code == 200
    assert len(ended.json()["data"]) == 1
    assert other_browser.get(f"{API}/auth/session").status_code == 401
    assert MobileDevice.objects.get().revoked_at is not None


def test_delete_signs_the_device_out_and_refresh_fails() -> None:
    make_user()
    issued = tokens()
    app = App(issued["access_token"])
    device = app.post(DEVICES, IPHONE).json()
    assert app.delete(f"{DEVICES}/{device['id']}").status_code == 204
    assert app.get(DEVICES).status_code == 401
    refreshed = token_request(
        {
            "grant_type": "refresh_token",
            "client_id": client_id(),
            "refresh_token": issued["refresh_token"],
        }
    )
    assert refreshed.status_code == 400
    # Signing in again on the same installation brings the device back (same id).
    again = App(tokens()["access_token"]).post(DEVICES, IPHONE)
    assert again.status_code == 200 and again.json()["id"] == device["id"]
    assert MobileDevice.objects.get().revoked_at is None


def test_another_persons_device_is_404() -> None:
    make_user()
    make_user("lee@birch.ca", name="Lee Chan")
    _, device = signed_in_app()
    stranger = App(tokens("lee@birch.ca")["access_token"])
    assert stranger.delete(f"{DEVICES}/{device['id']}").status_code == 404
    assert stranger.get(DEVICES).json() == {"results": []}
    assert MobileDevice.objects.get().revoked_at is None
    browser = _web("lee@birch.ca")
    refused = browser.delete(
        f"{API}/auth/sessions",
        {"sessions": [-MobileDevice.objects.get().pk]},
        content_type="application/json",
    )
    assert refused.status_code == 200
    assert MobileDevice.objects.get().revoked_at is None


def test_a_push_token_lives_on_one_device_only() -> None:
    make_user()
    make_user("lee@birch.ca", name="Lee Chan")
    signed_in_app()
    signed_in_app("lee@birch.ca")  # the same phone, now signed in by someone else
    tokens_by_user = dict(MobileDevice.objects.values_list("user__email", "push_token"))
    assert tokens_by_user == {"dana@maple.ca": "", "lee@birch.ca": IPHONE["push_token"]}


def test_a_new_sign_in_on_the_same_installation_replaces_the_old_one() -> None:
    make_user()
    first, device = signed_in_app()
    second = App(tokens()["access_token"])
    assert second.post(DEVICES, IPHONE).json()["id"] == device["id"]
    assert first.get(DEVICES).status_code == 401
    assert second.get(DEVICES).status_code == 200


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("device_id", "short"),
        ("platform", "windows"),
        ("app_version", "one"),
        ("push_token", "not-a-token"),
    ],
)
def test_registration_is_validated(field: str, value: str) -> None:
    make_user()
    app = App(tokens()["access_token"])
    response = app.post(DEVICES, {**IPHONE, field: value})
    assert response.status_code == 400
    assert field in response.json()
