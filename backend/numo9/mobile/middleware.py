"""``MobileClientMiddleware`` — the app's access token and client header (Y-01-T14, Y-01-T33).
Installed after allauth's session middleware and before the 2FA policy.

1. **Bearer token** (internal API, ``/api/v1/…``): a valid access token of the first-party client
   (``auth.resolve``) makes its person the request's user, so the middleware that follows — 2FA
   policy, impersonation, language, audit, tenant context, rate limits — treats an app request
   like a signed-in web request. The token is left on the request for
   ``MobileTokenAuthentication`` (no second lookup). An invalid token changes nothing here; DRF
   answers 401. The device the token belongs to is marked seen (at most once a minute).
2. **Client header** — ``X-Client: numo9-mobile/<version> (<ios|android>)``, sent by the app on
   every call. It is trusted only on a request signed in with the app's token (and on the token
   endpoint, where the sign-in itself is audited): then ``request.audit_client`` holds
   ``{"channel": "mobile", "platform", "app_version", "device_id"}`` and every audit event of the
   request records it in ``meta.client`` (A-04, ``audit.context``) — the log reads "via Numo9 iOS
   1.0.0". A web request that copies the header is not attributed to the app.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.http import HttpRequest, HttpResponse

from .auth import REQUEST_TOKEN, bearer_value, resolve
from .client import HEADER, parse_client

INTERNAL_API = "/api/v1/"
TOKEN_ENDPOINT = "/oauth/token/"  # noqa: S105 — a path


class MobileClientMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        from numo9.audit.context import client_ip

        from .devices import seen

        path = request.path_info
        token: Any = None
        device_id = None
        if path.startswith(INTERNAL_API):
            raw = bearer_value(request)
            token = resolve(raw) if raw is not None else None
            if token is not None:
                request.user = token.user
                setattr(request, REQUEST_TOKEN, token)
                device_id = seen(token, client_ip(request))
        client = parse_client(request.headers.get(HEADER))
        if client is not None and (token is not None or path == TOKEN_ENDPOINT):
            request.audit_client = {  # type: ignore[attr-defined]
                "channel": "mobile",
                "platform": client["platform"],
                "app_version": client["app_version"],
                "device_id": device_id,
            }
        return self.get_response(request)
