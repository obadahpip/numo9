"""Y-01-T14 — the native app's sign-in: first-party OAuth client, password grant at the token
endpoint with the web sign-in's rules, bearer tokens on the internal API only.

Checked: a verified person gets an access + refresh token (scope ``mobile``, audited sign-in);
wrong password / unverified email (a new verification email is sent) / locked account (429 with
Retry-After, even with the right password) / TOTP required, wrong and right (TOTP and recovery
code) each answer their own ``code``; refresh tokens rotate and a reused one ends the sign-in;
a public-API client can't use the password grant; the app's token works on ``/api/v1/`` without
CSRF while the web session keeps its CSRF check; an invalid bearer is 401, no credential stays
403; the app's tokens don't open the public API and public-API tokens don't open the internal
API; a person whose role needs 2FA but who hasn't enrolled is held back like on the web.
"""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.recovery_codes.internal.auth import RecoveryCodes
from allauth.mfa.totp.internal.auth import TOTP, format_hotp_value, generate_totp_secret, hotp_value
from django.conf import settings
from django.core import mail
from django.test import Client, override_settings

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.mobile.auth import client_id
from numo9.rbac.models import Role, RoleAssignment, RoleScope
from numo9.security import bruteforce
from tests.auth_helpers import PASSWORD, make_user
from tests.mobile_helpers import DEVICES, App, sign_in, token_request, tokens

pytestmark = pytest.mark.django_db


def _code(response: Any) -> str:
    body: dict[str, Any] = response.json()
    return str(body.get("code"))


def _current_totp(secret: str) -> str:
    counter = int(time.time()) // int(settings.MFA_TOTP_PERIOD)
    return str(format_hotp_value(hotp_value(secret, counter)))


def test_sign_in_issues_rotating_tokens_for_the_mobile_scope() -> None:
    user = make_user()
    body = tokens()
    assert body["token_type"] == "Bearer"  # noqa: S105 — the token type
    assert body["scope"] == "mobile"
    assert body["expires_in"] == 3600
    assert body["access_token"] and body["refresh_token"]
    event = AuditEvent.platform_events.filter(action="auth.login.succeeded", actor_user=user).get()
    assert event.meta["channel"] == "mobile"

    renewed = token_request(
        {
            "grant_type": "refresh_token",
            "client_id": client_id(),
            "refresh_token": body["refresh_token"],
        }
    )
    assert renewed.status_code == 200, renewed.content
    fresh = renewed.json()
    assert fresh["refresh_token"] != body["refresh_token"]
    assert App(fresh["access_token"]).get(DEVICES).status_code == 200
    # Reusing the rotated refresh token ends the whole sign-in (reuse protection).
    replay = token_request(
        {
            "grant_type": "refresh_token",
            "client_id": client_id(),
            "refresh_token": body["refresh_token"],
        }
    )
    assert replay.status_code == 400 and replay.json()["error"] == "invalid_grant"
    assert App(fresh["access_token"]).get(DEVICES).status_code == 401


def test_wrong_password_is_counted_and_audited() -> None:
    make_user()
    response = sign_in(password="not the password")  # noqa: S106 — test credential
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_grant"
    assert _code(response) == "auth.invalid_credentials"
    assert response.json()["error_description"]
    assert bruteforce.failures("dana@maple.ca") == 1
    assert AuditEvent.platform_events.filter(action="auth.login.failed").exists()
    unknown = sign_in("nobody@maple.ca")
    assert _code(unknown) == "auth.invalid_credentials"


@override_settings(NUMO9_LOGIN_LOCKOUT_THRESHOLD=3)
def test_locked_account_is_refused_even_with_the_right_password() -> None:
    make_user()
    for _ in range(3):
        sign_in(password="wrong")  # noqa: S106 — test credential
    locked = sign_in()
    assert locked.status_code == 429
    assert _code(locked) == "auth.account_locked"
    assert int(locked["Retry-After"]) > 0
    assert locked.json()["retry_after"] == int(locked["Retry-After"])
    assert AuditEvent.platform_events.filter(action="auth.login.locked").exists()


def test_french_error_text_follows_the_request_language() -> None:
    make_user()
    response = token_request(
        {
            "grant_type": "password",
            "client_id": client_id(),
            "username": "dana@maple.ca",
            "password": "wrong",
        },
        HTTP_ACCEPT_LANGUAGE="fr-CA",
    )
    assert _code(response) == "auth.invalid_credentials"
    assert "mot de passe" in response.json()["error_description"]


def test_unverified_email_gets_its_code_and_a_new_link() -> None:
    user = make_user()
    EmailAddress.objects.filter(user=user).update(verified=False)
    mail.outbox.clear()
    response = sign_in()
    assert response.status_code == 400
    assert _code(response) == "auth.email_unverified"
    assert [m.to for m in mail.outbox] == [["dana@maple.ca"]]
    # A wrong password never reveals that the address is unverified.
    assert _code(sign_in(password="wrong")) == "auth.invalid_credentials"  # noqa: S106


def test_two_factor_codes() -> None:
    user = make_user()
    secret = generate_totp_secret()
    TOTP.activate(user, secret)
    recovery = RecoveryCodes.activate(user)
    spare = recovery.get_unused_codes()[0]

    missing = sign_in()
    assert missing.status_code == 400 and _code(missing) == "auth.mfa_required"
    assert bruteforce.failures("dana@maple.ca") == 0  # asking for the code is not a failure

    wrong = sign_in(otp="000000")
    assert _code(wrong) in ("auth.mfa_invalid",)
    assert AuditEvent.platform_events.filter(action="auth.2fa.failed", actor_user=user).exists()

    assert sign_in(otp=_current_totp(secret)).status_code == 200
    assert sign_in(otp=spare).status_code == 200
    assert _code(sign_in(otp=spare)) == "auth.mfa_invalid"  # a recovery code works once


def test_public_api_clients_cannot_use_the_password_grant() -> None:
    from tests.public_api_helpers import org_and_owner
    from tests.test_public_api_oauth import _public_client

    make_user()
    org, owner = org_and_owner()
    other = _public_client(org, owner)
    assert other.application is not None
    response = token_request(
        {
            "grant_type": "password",
            "client_id": other.application.client_id,
            "username": "dana@maple.ca",
            "password": PASSWORD,
        }
    )
    assert response.status_code in (400, 401)
    assert "access_token" not in response.json()
    assert bruteforce.failures("dana@maple.ca") == 0  # the password was not even checked


def test_bearer_token_on_the_internal_api_without_csrf_while_sessions_keep_it() -> None:
    user = make_user()
    app = App(tokens()["access_token"])
    listed = app.get(DEVICES)
    assert listed.status_code == 200 and listed.json() == {"results": []}
    created = app.post(
        DEVICES, {"device_id": "install-0001", "platform": "android", "app_version": "1.0.0"}
    )
    assert created.status_code == 201, created.content  # no CSRF token needed with a bearer

    browser = Client(enforce_csrf_checks=True)
    browser.force_login(user)
    refused = browser.post(
        DEVICES,
        json.dumps({"device_id": "install-0002", "platform": "ios", "app_version": "1.0.0"}),
        content_type="application/json",
    )
    assert refused.status_code == 403  # the web session still needs its CSRF token


def test_invalid_bearer_is_401_and_no_credential_stays_403() -> None:
    bad = App("not-a-real-token").get(DEVICES)
    assert bad.status_code == 401
    assert bad["WWW-Authenticate"].startswith("Bearer")
    assert bad.json()["code"] == "auth.token_invalid"
    assert Client().get(DEVICES).status_code == 403


def test_tokens_stay_on_their_own_api() -> None:
    from tests.public_api_helpers import org_and_owner

    make_user()
    mobile = App(tokens()["access_token"])
    assert mobile.get("/api/public/v1/credential").status_code == 401

    org, owner = org_and_owner()
    from numo9.public_api import oauth
    from numo9.public_api.models import GrantKind
    from numo9.tenancy.context import org_context

    with org_context(org):
        integration, secret = oauth.register(
            org, name="Sync", grant=GrantKind.CLIENT_CREDENTIALS, scopes=["accounting:read"]
        )
    assert integration.application is not None
    issued = token_request(
        {
            "grant_type": "client_credentials",
            "client_id": integration.application.client_id,
            "client_secret": str(secret),
        }
    )
    assert issued.status_code == 200, issued.content
    assert App(issued.json()["access_token"]).get(DEVICES).status_code == 401


def test_two_factor_policy_holds_the_app_back_until_enrolled() -> None:
    owner = make_user("owner@numo9.ca")
    role = Role.objects.get(scope=RoleScope.PLATFORM, is_system=True, key="platform_owner")
    RoleAssignment.objects.create(role=role, user=owner)
    app = App(tokens("owner@numo9.ca")["access_token"])
    refused = app.get("/api/v1/platform/jobs")
    assert refused.status_code == 403
    assert refused.json()["code"] == "auth.two_factor_required"
    assert app.get(DEVICES).status_code == 200  # signing the app out stays possible


def test_inactive_person_cannot_sign_in_or_use_old_tokens() -> None:
    user = make_user()
    access = tokens()["access_token"]
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert App(access).get(DEVICES).status_code == 401
    assert _code(sign_in()) == "auth.invalid_credentials"
