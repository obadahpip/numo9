"""Tax-payment provider endpoints (P-06).

- ``GET /api/v1/o/<org>/tax-payments/route`` (P-06-T15) — the route settings and their choices
  (``numo9.taxproviders.routes.route_data``) with ``can.manage``; permission
  ``tax.payment_route.view``, feature ``tax.payments.read``.
- ``PUT /api/v1/o/<org>/tax-payments/route`` ``{"route", "provider_key"?, "source_account"?,
  "bank_file_format"?, "bank_file_originator"?}`` — save (400 with ``taxproviders.route.*``
  codes); ``tax.payment_route.manage``, ``tax.payments.write``.
- ``POST /api/v1/o/<org>/tax-payments/route/test`` ``{"route"?, "provider_key"?}`` — "Test
  connection": the provider's health (``ok``, ``configured``, ``message``, ``latency_ms``) of the
  given or the saved route; ``tax.payment_route.view``, ``tax.payments.read``.

- ``POST /api/v1/taxpayments/providers/<provider_key>/webhook`` (P-06-T14) — public, signed by
  the provider (``numo9.taxproviders.webhooks``): 403 bad / stale / unconfigured signature, 404
  a provider without webhooks or an unknown payment, 400 a malformed event, 200 with ``status``
  ``applied`` / ``unchanged`` / ``duplicate`` (a replay is processed once).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.orgsettings.api import drf_errors
from numo9.rbac.drf import PUBLIC, requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from .permissions import ROUTE_MANAGE, ROUTE_VIEW

READ = "tax.payments.read"
WRITE = "tax.payments.write"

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


# ---- route settings (P-06-T15) -------------------------------------------------------------


def _with_can(data: dict[str, Any], request: Request) -> dict[str, Any]:
    organisation = current_org()
    data["can"] = {
        "manage": bool(
            organisation is not None and has_perm(request.user, organisation, ROUTE_MANAGE.key)
        )
    }
    return data


class RouteSerializer(serializers.Serializer[Any]):
    route = serializers.CharField(max_length=16)
    provider_key = serializers.CharField(max_length=40, required=False, allow_blank=True)
    source_account = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    bank_file_format = serializers.CharField(max_length=8, required=False, allow_blank=True)
    bank_file_originator = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class RouteTestSerializer(serializers.Serializer[Any]):
    route = serializers.CharField(max_length=16, required=False, allow_blank=True)
    provider_key = serializers.CharField(max_length=40, required=False, allow_blank=True)


class RouteView(APIView):
    """The organisation's tax-payment route (module docstring)."""

    @requires_permission(ROUTE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="taxpayments_route_get",
        summary="Tax-payment route settings and choices",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .routes import route_data

        return Response(_with_can(route_data(current_org()), request))

    @requires_permission(ROUTE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="taxpayments_route_put",
        summary="Choose the tax-payment route",
        request=RouteSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        from .routes import save_route

        body = RouteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            data = save_route(current_org(), dict(body.validated_data), request.user)
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(_with_can(data, request))


class RouteTestView(APIView):
    """Test connection (module docstring)."""

    @requires_permission(ROUTE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="taxpayments_route_test",
        summary="Test the tax-payment provider connection",
        request=RouteTestSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .routes import test_connection

        body = RouteTestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        values = body.validated_data
        return Response(
            test_connection(
                current_org(),
                values.get("route") or None,
                values.get("provider_key") or None,
            )
        )
