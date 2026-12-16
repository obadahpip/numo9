"""OAuth 2.0 for the public API (W-01-T06, ADR-0019 § Credentials) — django-oauth-toolkit.

- ``register(organisation, …)`` creates an ``OAuthClient`` and its DOT ``Application`` —
  authorisation code (public client: PKCE S256 required, no secret) or client credentials
  (confidential: the secret is returned once; DOT stores only its hash).
- ``Numo9OAuth2Validator`` caps every requested scope at the client's scopes (and defaults to
  them), and refuses tokens for disabled clients. The native app's first-party client
  (``numo9-mobile``, Y-01-T14) is the one exception, handled by ``numo9.mobile.oauth``: scope
  ``mobile``, the password grant (the app's own sign-in screen, with Numo9's lockout, email
  verification and TOTP rules) and refresh tokens; its tokens work on the internal API only.
- ``AuthorizeView`` — the consent screen: the person must be signed in (otherwise the web app's
  login page, then back) and able to open the client's organisation; it lists what the app may
  do **by product**, with the person's own permissions as the limit.
- ``OAuthTokenAuthentication`` — DRF authentication of bearer access tokens, resolved to a
  ``Principal`` of the client's organisation: delegated (the person's permissions apply) for
  authorisation-code tokens, the organisation's integration for client credentials. A person
  who can no longer open the organisation loses the token's access at once.

Endpoints (outside ``/api/``, DOT's own views): ``/oauth/authorize/``, ``/oauth/token/``,
``/oauth/revoke/``, ``/oauth/introspect/``. Refresh tokens rotate on every use; reusing an old
one revokes the whole chain (``REFRESH_TOKEN_REUSE_PROTECTION``).
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from oauth2_provider.models import get_application_model
from oauth2_provider.oauth2_validators import OAuth2Validator
from oauth2_provider.views import AuthorizationView
from rest_framework.request import Request

from numo9.tenancy.access import can_access

from .auth import KEY_PREFIX, Principal, bearer_token
from .models import GrantKind, OAuthClient
from .scopes import SCOPES

Application = get_application_model()


def client_for(application: Any) -> OAuthClient | None:
    if application is None:
        return None
    return (
        OAuthClient._base_manager.select_related("organisation")
        .filter(application=application, disabled_at__isnull=True, deleted_at__isnull=True)
        .first()
    )


def register(
    organisation: Any,
    *,
    name: str,
    grant: str,
    scopes: list[str],
    redirect_uris: list[str] | None = None,
    created_by: Any = None,
) -> tuple[OAuthClient, str | None]:
    """Create the client and its application; returns the client and the plain secret
    (client credentials only — shown once), or None for public clients."""
    uris = " ".join(redirect_uris or [])
    client = OAuthClient(
        organisation=organisation,
        name=name.strip(),
        grant=grant,
        scopes=scopes,
        redirect_uris=uris,
        created_by=created_by,
    )
    client.full_clean(exclude=["organisation", "created_by", "application"])
    secret: str | None = None
    with transaction.atomic():
        if grant == GrantKind.CLIENT_CREDENTIALS:
            from oauth2_provider.generators import generate_client_secret

            secret = generate_client_secret()
            application = Application(
                name=name.strip(),
                user=created_by,
                client_type=Application.CLIENT_CONFIDENTIAL,
                authorization_grant_type=Application.GRANT_CLIENT_CREDENTIALS,
                client_secret=secret,
            )
        else:
            application = Application(
                name=name.strip(),
                user=created_by,
                client_type=Application.CLIENT_PUBLIC,
                authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
                redirect_uris=uris,
                client_secret="",
                hash_client_secret=False,
            )
        application.full_clean(exclude=["user", "client_secret"])
        application.save()
        client.application = application
        client.save()
    return client, secret


def disable(client: OAuthClient) -> None:
    """Stop the client: its application (and with it every token) is deleted."""
    from django.utils import timezone

    with transaction.atomic():
        application = client.application
        client.disabled_at = timezone.now()
        client.application = None
        client.save(update_fields=["disabled_at", "application", "updated_at"])
        if application is not None:
            application.delete()


class Numo9OAuth2Validator(OAuth2Validator):  # type: ignore[misc]  # untyped library
    def _client_scopes(self, client: Any) -> set[str]:
        from numo9.mobile.oauth import client_scopes

        first_party = client_scopes(client)
        if first_party is not None:
            return first_party
        found = client_for(client)
        return set(found.scopes) if found is not None else set()

    def validate_scopes(
        self,
        client_id: str,
        scopes: list[str],
        client: Any,
        request: Any,
        *args: Any,
        **kwargs: Any,
    ) -> bool:
        allowed = self._client_scopes(client)
        return bool(scopes) and set(scopes) <= allowed

    def get_default_scopes(
        self, client_id: str, request: Any, *args: Any, **kwargs: Any
    ) -> list[str]:
        return sorted(self._client_scopes(request.client))

    def validate_grant_type(
        self, client_id: str, grant_type: str, client: Any, request: Any, *args: Any, **kwargs: Any
    ) -> bool:
        from numo9.mobile.oauth import grant_allowed

        first_party = grant_allowed(client, grant_type)
        if first_party is not None:
            return first_party
        if client_for(client) is None:
            return False
        return bool(
            super().validate_grant_type(client_id, grant_type, client, request, *args, **kwargs)
        )

    def validate_user(
        self, username: str, password: str, client: Any, request: Any, *args: Any, **kwargs: Any
    ) -> bool:
        """The password grant exists for the first-party app only (``numo9.mobile.oauth``);
        for any other client the credentials are not even checked."""
        from numo9.mobile.auth import is_first_party
        from numo9.mobile.oauth import validate_user

        if not is_first_party(client):
            return False
        return validate_user(username, password, request, self.build_http_request(request))


class AuthorizeView(AuthorizationView):  # type: ignore[misc]  # untyped library
    """The consent screen (module docstring)."""

    template_name = "public_api/oauth_authorize.html"

    def get_login_url(self) -> str:
        return f"{settings.FRONTEND_URL}/login"

    def dispatch(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        if request.user.is_authenticated:
            application = Application.objects.filter(
                client_id=request.GET.get("client_id") or request.POST.get("client_id") or ""
            ).first()
            client = client_for(application)
            if client is not None and not can_access(request.user, client.organisation):
                return self.refused(client)
        return super().dispatch(request, *args, **kwargs)

    def refused(self, client: OAuthClient) -> HttpResponse:
        from django.template.response import TemplateResponse

        return TemplateResponse(
            self.request,
            self.template_name,
            {"refused": True, "organisation": client.organisation, "app_name": client.name},
            status=403,
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context: dict[str, Any] = super().get_context_data(**kwargs)
        application = kwargs.get("application") or context.get("application")
        client = client_for(application)
        products: OrderedDict[str, list[str]] = OrderedDict()
        for name in kwargs.get("scopes") or context.get("scopes") or []:
            scope = SCOPES.get(name)
            if scope is not None:
                products.setdefault(str(scope.label).split(" — ")[0], []).append(
                    str(scope.description)
                )
        context["products"] = list(products.items())
        context["organisation"] = client.organisation if client else None
        return context


class OAuthTokenAuthentication(OAuth2Authentication):  # type: ignore[misc]  # untyped library
    """Bearer access tokens of DOT → ``Principal`` (module docstring)."""

    www_authenticate_realm = "numo9"

    def authenticate(self, request: Request) -> tuple[Any, Principal] | None:
        token = bearer_token(request)
        if token is None or token.startswith(KEY_PREFIX):
            return None
        result = super().authenticate(request)
        if result is None:
            from .auth import _failed

            raise _failed()
        user, access_token = result
        client = client_for(access_token.application)
        if client is None:
            from .auth import _failed

            raise _failed()
        organisation = client.organisation
        delegated = user is not None
        if delegated and not can_access(user, organisation):
            from .auth import _failed

            raise _failed()
        granted = set(access_token.scope.split()) & set(client.scopes)
        principal = Principal(
            kind="oauth",
            id=str(client.public_id),
            name=client.name,
            organisation=organisation,
            scopes=frozenset(granted),
            user=user if delegated else client.created_by,
            delegated=delegated,
            record=client,
        )
        from django.contrib.auth.models import AnonymousUser

        acting = principal.user if principal.user is not None else AnonymousUser()
        return acting, principal

    def authenticate_header(self, request: Request) -> str:
        return 'Bearer realm="numo9"'
