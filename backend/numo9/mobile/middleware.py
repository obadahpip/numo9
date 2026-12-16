"""``MobileClientMiddleware`` — the app's access token on every internal API request (Y-01-T14).
Installed after allauth's session middleware and before the 2FA policy.

A valid access token of the first-party client (``auth.resolve``) in ``Authorization: Bearer``
on ``/api/v1/…`` makes its person the request's user, so the middleware that follows — 2FA policy,
impersonation, language, audit, tenant context, rate limits — treats an app request like a
signed-in web request. The token is left on the request for ``MobileTokenAuthentication`` (no
second lookup). An invalid token changes nothing here; DRF answers 401. The device the token
belongs to is marked seen (at most once a minute).
"""

from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from .auth import REQUEST_TOKEN, bearer_value, resolve

INTERNAL_API = "/api/v1/"


class MobileClientMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path_info.startswith(INTERNAL_API):
            raw = bearer_value(request)
            token = resolve(raw) if raw is not None else None
            if token is not None:
                from numo9.audit.context import client_ip

                from .devices import seen

                request.user = token.user
                setattr(request, REQUEST_TOKEN, token)
                seen(token, client_ip(request))
        return self.get_response(request)
