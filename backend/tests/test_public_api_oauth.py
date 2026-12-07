"""W-01-T06 — OAuth 2.0 through django-oauth-toolkit: the authorisation-code flow with PKCE
completes in the test client (consent screen listing scopes as products → code → tokens → API
call acting for the person), refresh tokens rotate and a reused one is refused, PKCE is
required, scopes are capped at the client's, a person who can't open the organisation can't
consent, client credentials act for the organisation, and disabling the client revokes its
tokens."""

from __future__ import annotations

import base64
import hashlib
import secrets
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import Client

from numo9.public_api import oauth
from numo9.public_api.models import GrantKind
from numo9.tenancy.context import org_context
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db

REDIRECT = "https://app.example.ca/callback"
CREDENTIAL = "/api/public/v1/credential"


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge.decode().rstrip("=")


def _public_client(
    org: Any, owner: Any, scopes: tuple[str, ...] = ("accounting:read", "accounting:write")
) -> Any:
    with org_context(org):
        client, secret = oauth.register(
            org,
            name="Numo9 Field",
            grant=GrantKind.AUTHORIZATION_CODE,
            scopes=list(scopes),
            redirect_uris=[REDIRECT],
            created_by=owner,
        )
    assert secret is None
    return client


def _authorize_params(
    client: Any, challenge: str, scope: str = "accounting:read"
) -> dict[str, str]:
    return {
        "response_type": "code",
        "client_id": client.application.client_id,
        "redirect_uri": REDIRECT,
        "scope": scope,
        "state": "xyz",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }


def _get_code(browser: Client, client: Any, challenge: str, scope: str = "accounting:read") -> str:
    params = _authorize_params(client, challenge, scope)
    consent = browser.get("/oauth/authorize/", params)
    assert consent.status_code == 200, consent.content
    page = consent.content.decode()
    assert "Numo9 Field wants to access" in page and "Maple &amp; Pine Supply Co." in page
    assert "<strong>Accounting</strong>" in page  # scopes shown as products
    allowed = browser.post("/oauth/authorize/", {**params, "allow": "Authorize"})
    assert allowed.status_code == 302, allowed.content
    location = urlparse(allowed["Location"])
    query = parse_qs(location.query)
    assert location.geturl().startswith(REDIRECT) and query["state"] == ["xyz"]
    return query["code"][0]


def _token(data: dict[str, str], **extra: Any) -> dict[str, Any]:
    response = Client().post("/oauth/token/", data, **extra)
    return {"status": response.status_code, **response.json()}


def test_authorization_code_with_pkce_end_to_end() -> None:
    org, owner = org_and_owner()
    client = _public_client(org, owner)
    browser = Client()
    browser.force_login(owner)
    verifier, challenge = _pkce()
    code = _get_code(browser, client, challenge, "accounting:read accounting:write")
    tokens = _token(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "client_id": client.application.client_id,
            "code_verifier": verifier,
        }
    )
    assert tokens["status"] == 200, tokens
    assert tokens["token_type"] == "Bearer"  # noqa: S105 — the token type, not a secret
    assert tokens["expires_in"] == 3600
    assert set(tokens["scope"].split()) == {"accounting:read", "accounting:write"}
    me = Client().get(CREDENTIAL, headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200, me.content
    body = me.json()
    assert (body["kind"], body["id"], body["organisation"]["id"]) == (
        "oauth",
        str(client.public_id),
        str(org.public_id),
    )
    assert body["scopes"] == ["accounting:read", "accounting:write"]

    # Refresh rotation: a new pair; the old refresh token is refused afterwards.
    refreshed = _token(
        {
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": client.application.client_id,
        }
    )
    assert refreshed["status"] == 200 and refreshed["refresh_token"] != tokens["refresh_token"]
    reused = _token(
        {
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": client.application.client_id,
        }
    )
    assert reused["status"] == 400 and reused["error"] == "invalid_grant"


def test_pkce_is_required_and_verifier_checked() -> None:
    org, owner = org_and_owner()
    client = _public_client(org, owner)
    browser = Client()
    browser.force_login(owner)
    params = _authorize_params(client, "x")
    del params["code_challenge"], params["code_challenge_method"]
    response = browser.get("/oauth/authorize/", params)
    assert response.status_code in (302, 400)
    if response.status_code == 302:
        assert "error=invalid_request" in response["Location"]
    _verifier, challenge = _pkce()
    code = _get_code(browser, client, challenge)
    wrong = _token(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT,
            "client_id": client.application.client_id,
            "code_verifier": "not-the-verifier-" + "x" * 40,
        }
    )
    assert wrong["status"] == 400 and wrong["error"] == "invalid_grant"


def test_scopes_capped_at_the_client() -> None:
    org, owner = org_and_owner()
    client = _public_client(org, owner, scopes=("accounting:read",))
    browser = Client()
    browser.force_login(owner)
    _v, challenge = _pkce()
    response = browser.get(
        "/oauth/authorize/", _authorize_params(client, challenge, "payroll:read")
    )
    assert response.status_code == 302 and "error=invalid_scope" in response["Location"]


def test_person_outside_the_organisation_cannot_consent() -> None:
    org, owner = org_and_owner()
    _other_org, outsider = org_and_owner("Other Co.", "eve@other.ca")
    client = _public_client(org, owner)
    browser = Client()
    browser.force_login(outsider)
    _v, challenge = _pkce()
    response = browser.get("/oauth/authorize/", _authorize_params(client, challenge))
    assert response.status_code == 403
    assert "You don't have access to Maple &amp; Pine Supply Co. —" in response.content.decode()


def test_anonymous_person_is_sent_to_login() -> None:
    org, owner = org_and_owner()
    client = _public_client(org, owner)
    _v, challenge = _pkce()
    response = Client().get("/oauth/authorize/", _authorize_params(client, challenge))
    assert response.status_code == 302 and "/login?next=" in response["Location"]


def test_client_credentials_act_for_the_organisation_and_disable_revokes() -> None:
    org, owner = org_and_owner()
    with org_context(org):
        client, secret = oauth.register(
            org,
            name="Warehouse server",
            grant=GrantKind.CLIENT_CREDENTIALS,
            scopes=["inventory:read"],
            created_by=owner,
        )
    assert secret
    application: Any = client.application
    basic = base64.b64encode(f"{application.client_id}:{secret}".encode()).decode()
    tokens = _token(
        {"grant_type": "client_credentials", "scope": "inventory:read"},
        HTTP_AUTHORIZATION=f"Basic {basic}",
    )
    assert tokens["status"] == 200, tokens
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = Client().get(CREDENTIAL, headers=headers)
    assert me.status_code == 200 and me.json()["scopes"] == ["inventory:read"]
    bad = _token(
        {"grant_type": "client_credentials"},
        HTTP_AUTHORIZATION="Basic " + base64.b64encode(b"nope:nope").decode(),
    )
    assert bad["status"] == 401
    with org_context(org):
        oauth.disable(client)
    gone = Client().get(CREDENTIAL, headers=headers)
    assert gone.status_code == 401 and gone.json()["code"] == "unauthenticated"


def test_unknown_bearer_token_is_401() -> None:
    response = Client().get(CREDENTIAL, headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401 and response["Content-Type"] == "application/problem+json"
