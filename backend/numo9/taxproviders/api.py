"""Tax-payment provider endpoints (P-06).

- ``POST /api/v1/taxpayments/providers/<provider_key>/webhook`` (P-06-T14) — public, signed by
  the provider (``numo9.taxproviders.webhooks``): 403 bad / stale / unconfigured signature, 404
  a provider without webhooks or an unknown payment, 400 a malformed event, 200 with ``status``
  ``applied`` / ``unchanged`` / ``duplicate`` (a replay is processed once).
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import PUBLIC, requires_permission

MAX_BODY = 64 * 1024


class ProviderWebhookView(APIView):
    """The provider posts one signed status event (module docstring)."""

    authentication_classes: list[type] = []
    parser_classes: list[type] = []
    required_feature = CORE  # the payment's organisation is found from the event

    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="taxproviders_webhook",
        summary="A tax-payment provider's status event (HMAC-signed)",
        request={"application/json": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
        auth=[],
    )
    def post(self, request: Request, provider_key: str) -> Response:
        from . import webhooks
        from .registry import registry

        entry = registry.entry(provider_key)
        if entry is None or not entry.cls.supports_webhooks:
            return _answer(404, "taxproviders.webhook.provider", "No such provider webhook.")
        body = request.stream.read(MAX_BODY + 1) if request.stream else b""
        if len(body) > MAX_BODY:
            return _answer(413, "taxproviders.webhook.too_large", "Event too large.")
        try:
            webhooks.verify(
                body, request.headers.get(webhooks.HEADER, ""), webhooks.secret_for(provider_key)
            )
        except webhooks.BadSignature:
            return _answer(403, "taxproviders.webhook.signature", "Invalid signature.")
        try:
            handled = webhooks.handle(registry.get(provider_key), body)
        except webhooks.BadEvent as error:
            return _answer(400, "taxproviders.webhook.event", str(error))
        if handled.status == "unknown_payment":
            return _answer(404, "taxproviders.webhook.payment", "Unknown payment reference.")
        payload: dict[str, Any] = {"status": handled.status}
        if handled.event is not None:
            payload["event"] = handled.event.event_id
        return Response(payload, status=status.HTTP_200_OK)


def _answer(code: int, error: str, detail: str) -> Response:
    return Response({"code": error, "detail": detail}, status=code)
