"""The app's native sign-in at the token endpoint (Y-01-T14, for the Y-01-T16 login screen).

The app shows its own email + password screen and posts to django-oauth-toolkit's token endpoint
as the first-party public client — the resource-owner password grant, allowed for **this client
only** (``public_api.oauth.Numo9OAuth2Validator`` asks ``validate_grant_type`` /
``validate_user`` here when the client is ``numo9-mobile``; public API clients never get it)::

    POST /oauth/token/   (application/x-www-form-urlencoded)
    grant_type=password&client_id=numo9-mobile&username=<email>&password=<password>
        [&otp=<6-digit TOTP code or a recovery code>][&captcha=<token>][&scope=mobile]

The rules are the web sign-in's (A-02), enforced in the same order and by the same code:

1. **lockout and CAPTCHA** (S-03-T07) and allauth's per-IP limit — through Numo9's account
   adapter (``AccountAdapter.authenticate``): a locked address answers ``429`` with
   ``Retry-After`` even with the right password (audited ``auth.login.locked``); after 5 failures
   a configured CAPTCHA needs a ``captcha`` token;
2. **email and password** — a wrong pair counts a failure (audited ``auth.login.failed``);
3. **verified email** (``ACCOUNT_EMAIL_VERIFICATION = "mandatory"``) — an unverified person gets
   a new verification email (allauth's own rate limit applies) and ``auth.email_unverified``;
4. **two-factor authentication** — a person with an authenticator app must send ``otp`` (a TOTP
   code or an unused recovery code): none → ``auth.mfa_required`` (nothing counted), a wrong one
   → ``auth.mfa_invalid`` (audited ``auth.2fa.failed``, counted towards the lockout).

Errors are OAuth error responses (``error`` = ``invalid_grant``, or ``invalid_request`` for a
missing parameter) with Numo9's stable ``code`` and a translated ``error_description``::

    {"error": "invalid_grant", "code": "auth.mfa_required",
     "error_description": "Enter the 6-digit code from your authenticator app…"}

A successful sign-in is audited ``auth.login.succeeded`` (``meta.channel = "mobile"``).
Someone whose role requires 2FA but who has not enrolled yet gets tokens, then the same
``403 auth.two_factor_required`` as on the web for every call but the allowed ones.
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import ValidationError
from django.http import HttpRequest
from oauthlib.oauth2.rfc6749.errors import OAuth2Error  # type: ignore[import-untyped]

from numo9.i18n import errors
from numo9.i18n.errors import ErrorMessage

from .auth import SCOPE, is_first_party

logger = logging.getLogger("numo9.mobile.oauth")

#: Grants the first-party client may use at the token endpoint.
GRANTS = frozenset({"password", "refresh_token"})


class MobileSignInError(OAuth2Error):  # type: ignore[misc]  # oauthlib is untyped
    """An OAuth error response carrying Numo9's ``code`` (and ``retry_after`` when locked)."""

    error = "invalid_grant"

    def __init__(
        self, message: ErrorMessage, *, retry_after: int | None = None, **params: Any
    ) -> None:
        self.code = message.code
        self.retry_after = retry_after
        super().__init__(description=message.text(**params), status_code=message.status)

    @property
    def twotuples(self) -> list[tuple[str, Any]]:
        pairs: list[tuple[str, Any]] = [*super().twotuples, ("code", self.code)]
        if self.retry_after:
            pairs.append(("retry_after", self.retry_after))
        return pairs

    @property
    def headers(self) -> dict[str, str]:
        headers: dict[str, str] = dict(super().headers)
        if self.retry_after:
            headers["Retry-After"] = str(self.retry_after)
        return headers


def _params(request: Any) -> dict[str, str]:
    return {str(k): str(v) for k, v in (request.decoded_body or [])}


def _locked(email: str) -> MobileSignInError:
    from django.conf import settings

    from numo9.security import bruteforce

    seconds = bruteforce.locked_for(email) or int(settings.NUMO9_LOGIN_LOCKOUT_SECONDS)
    return MobileSignInError(
        errors.AUTH_ACCOUNT_LOCKED, retry_after=seconds, minutes=max(1, -(-seconds // 60))
    )


def _verified(user: Any) -> bool:
    from allauth.account.models import EmailAddress

    return bool(EmailAddress.objects.filter(user=user, email__iexact=user.email, verified=True))


def _send_verification(http: HttpRequest, user: Any) -> None:
    from allauth.account.internal.flows.email_verification import (
        send_verification_email_for_user,
    )

    try:
        send_verification_email_for_user(http, user)
    except Exception:  # the answer stays "verify your email" even if the email couldn't go out
        logger.exception("mobile.signin.verification_email_failed")


def _second_factor(http: HttpRequest, user: Any, email: str, code: str) -> None:
    """Raise unless ``user`` has no authenticator app or ``code`` is a valid TOTP/recovery
    code."""
    from allauth.mfa.models import Authenticator
    from allauth.mfa.recovery_codes.internal.auth import RecoveryCodes
    from allauth.mfa.totp.internal.auth import TOTP

    from numo9.audit.auth_events import on_mfa_failed
    from numo9.security import bruteforce

    authenticators = {a.type: a for a in Authenticator.objects.filter(user=user)}
    totp = authenticators.get(Authenticator.Type.TOTP)
    if totp is None:
        return
    code = code.strip().replace(" ", "")
    if not code:
        raise MobileSignInError(errors.AUTH_MFA_REQUIRED)
    if TOTP(totp).validate_code(code):
        totp.record_usage()
        return
    recovery = authenticators.get(Authenticator.Type.RECOVERY_CODES)
    if recovery is not None and RecoveryCodes(recovery).validate_code(code):
        recovery.record_usage()
        return
    on_mfa_failed(None, request=http, user=user, authenticator=totp)
    if bruteforce.record_failure(email):
        raise _locked(email)
    raise MobileSignInError(errors.AUTH_MFA_INVALID)


def validate_user(username: str, password: str, request: Any, http: HttpRequest) -> bool:
    """The first-party password grant: steps 1–4 of the module docstring. Sets
    ``request.user`` and returns True, or raises ``MobileSignInError``."""
    from allauth.account.adapter import get_adapter

    from numo9.accounts.models import normalise_email
    from numo9.audit.auth_events import _for_user

    email = normalise_email(username or "")
    params = _params(request)
    adapter = get_adapter(http)
    try:
        user = adapter.authenticate(http, email=email, password=password)
    except ValidationError as exc:
        codes = {error.code for error in exc.error_list}
        if "too_many_login_attempts" in codes:
            raise _locked(email) from None
        if "captcha_required" in codes:
            raise MobileSignInError(errors.AUTH_CAPTCHA_REQUIRED) from None
        raise MobileSignInError(errors.AUTH_INVALID_CREDENTIALS) from None
    if user is None or not user.is_active:
        raise MobileSignInError(errors.AUTH_INVALID_CREDENTIALS)
    if not _verified(user):
        _send_verification(http, user)
        raise MobileSignInError(errors.AUTH_EMAIL_UNVERIFIED)
    _second_factor(http, user, email, params.get("otp", ""))
    request.user = user
    _for_user("auth.login.succeeded", user, http, meta={"channel": "mobile"})
    return True


def client_scopes(client: Any) -> set[str] | None:
    """The first-party client's scopes, or None for any other client."""
    return {SCOPE} if is_first_party(client) else None


def grant_allowed(client: Any, grant_type: str) -> bool | None:
    """Whether the first-party client may use ``grant_type``; None for any other client."""
    return grant_type in GRANTS if is_first_party(client) else None
