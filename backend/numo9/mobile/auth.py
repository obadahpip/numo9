"""The app's sign-in on the internal API: first-party OAuth 2.0 access tokens (Y-01-T14).

The native app is **one** OAuth client of django-oauth-toolkit (W-01-T06): ``numo9-mobile``
(``settings.NUMO9_MOBILE_OAUTH_CLIENT_ID``), a *public* client (no secret — an app binary can't
keep one) created by the data migration ``0002_first_party_client``. It signs in at
``POST /oauth/token/`` (``numo9.mobile.oauth``: email + password, the same lockout, email
verification and TOTP rules as the web sign-in) and gets an access token (1 hour) and a refresh
token that rotates on every use; reusing an old refresh token revokes the whole sign-in.

Its access tokens are accepted on the **internal** API (``/api/v1/…``) only:

- ``MobileClientMiddleware`` (``middleware.py``) resolves ``Authorization: Bearer <token>`` early,
  so the request's user is known to the middleware that follows (2FA policy, tenant context,
  locale, audit) exactly as for a web session;
- ``MobileTokenAuthentication`` (first in ``REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"]``)
  makes it the DRF authentication of the request. A bearer request is not a browser request: no
  cookie is involved, so no CSRF check applies to it — while session requests keep
  ``SessionAuthentication`` and its CSRF check, unchanged. A bearer value that is not a valid,
  unexpired token of the first-party client answers **401** (``WWW-Authenticate: Bearer``) so
  the app refreshes or signs in again; requests without a bearer token behave as before.

Tokens of public-API clients (W-01) are refused here, and the first-party client's tokens are
refused by the public API (``public_api.oauth.client_for`` finds no ``OAuthClient`` for it).
"""

from __future__ import annotations

import hashlib
from typing import Any

from django.conf import settings
from django.http import HttpRequest
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from oauth2_provider.models import get_access_token_model
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

#: The only scope of the first-party client: "the person's own access, through the app".
SCOPE = "mobile"
#: Public API keys start with this (W-01-T05); they are never first-party tokens.
API_KEY_PREFIX = "n9_"
#: The attribute ``MobileClientMiddleware`` leaves on the Django request.
REQUEST_TOKEN = "mobile_token"  # noqa: S105 — an attribute name


def client_id() -> str:
    return str(getattr(settings, "NUMO9_MOBILE_OAUTH_CLIENT_ID", "numo9-mobile"))


def ensure_client() -> Any:
    """The first-party ``Application`` (created by migration 0002; this re-creates it after a
    test flush or a hand-made database)."""
    from oauth2_provider.models import get_application_model

    application, _ = get_application_model().objects.get_or_create(
        client_id=client_id(),
        defaults={
            "name": "Numo9 mobile app",
            "client_type": "public",
            "authorization_grant_type": "password",
            "client_secret": "",
            "hash_client_secret": False,
            "redirect_uris": "",
            "skip_authorization": True,
        },
    )
    return application


def is_first_party(application: Any) -> bool:
    return application is not None and getattr(application, "client_id", None) == client_id()


def bearer_value(request: HttpRequest | Request) -> str | None:
    """The bearer token of the request, unless it is a public API key."""
    meta = request.META
    scheme, _, value = str(meta.get("HTTP_AUTHORIZATION", "")).partition(" ")
    value = value.strip()
    if scheme.lower() != "bearer" or not value or value.startswith(API_KEY_PREFIX):
        return None
    return value


def resolve(raw: str) -> Any:
    """The valid first-party ``AccessToken`` for ``raw`` — unexpired, of ``numo9-mobile``, with
    the ``mobile`` scope, of an active person — or ``None``."""
    checksum = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    token = (
        get_access_token_model()
        .objects.select_related("user", "application")
        .filter(token_checksum=checksum)
        .first()
    )
    if token is None or not is_first_party(token.application):
        return None
    user = token.user
    if user is None or not user.is_active or not token.is_valid([SCOPE]):
        return None
    return token


def _failed() -> AuthenticationFailed:
    from numo9.i18n.errors import AUTH_TOKEN_INVALID

    return AuthenticationFailed(AUTH_TOKEN_INVALID.text(), code=AUTH_TOKEN_INVALID.code)


class MobileTokenAuthentication(BaseAuthentication):
    """DRF authentication of the app's bearer access tokens (module docstring)."""

    def authenticate(self, request: Request) -> tuple[Any, Any] | None:
        raw = bearer_value(request)
        if raw is None:
            return None
        token = getattr(request._request, REQUEST_TOKEN, None) or resolve(raw)
        if token is None:
            raise _failed()
        return token.user, token

    def authenticate_header(self, request: Request) -> str | None:
        # Only bearer requests get a challenge (401); a web request without a session keeps its
        # 403, as before this class existed.
        if bearer_value(request) is None:
            return None
        return 'Bearer realm="numo9", error="invalid_token"'


class MobileTokenScheme(OpenApiAuthenticationExtension):  # type: ignore[no-untyped-call]
    """The app's bearer tokens in the internal OpenAPI document."""

    target_class = "numo9.mobile.auth.MobileTokenAuthentication"
    name = "numo9MobileToken"

    def get_security_definition(self, auto_schema: Any) -> dict[str, Any]:
        return {
            "type": "oauth2",
            "description": (
                "Access token of the first-party Numo9 app (client id "
                f"`{client_id()}`), from POST /oauth/token/ — password grant with the "
                "person's email, password and, when they use two-factor authentication, `otp`; "
                "refresh_token grant to renew (the refresh token rotates)."
            ),
            "flows": {
                "password": {
                    "tokenUrl": "/oauth/token/",
                    "refreshUrl": "/oauth/token/",
                    "scopes": {SCOPE: "The person's own access, through the Numo9 app"},
                }
            },
        }
