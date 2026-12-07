"""Settings › Developers API of the web app (W-01-T27 request log; T28 keys, OAuth apps,
webhooks), under ``/api/v1/o/<org>/developers/``.

Permission ``organisation.settings.manage`` (owners and admins), feature ``CORE``: every
organisation can integrate; what a credential may then do is limited by its scopes and the
package (402 at call time). Another organisation's rows are a 404 (organisation-scoped managers
and row-level security).

- ``request-log`` — GET the last calls (newest first): ``?credential=<id>`` one key or app,
  ``?status=2xx|4xx|5xx``, ``?before=<ISO time>`` the next page, ``?limit=`` 1–200 (default 50).
- ``scopes`` — GET the scope catalogue grouped by product, each product marked in or out of the
  organisation's package (the scope picker greys out the others);
- ``keys`` — GET the keys (prefix only, never the secret); POST ``{name, scopes, mode?,
  expires_at?}`` creates one and returns the plain key **once**; ``keys/<id>/revoke`` — POST
  ``{confirm}`` = the key's name typed (immediate);
- ``oauth-apps`` — GET / POST ``{name, grant, scopes, redirect_uris}`` (a client-credentials
  secret is returned once); ``oauth-apps/<id>/disable`` — POST ``{confirm}`` = its name;
- ``webhook-events`` — GET the subscribable event catalogue;
- ``webhooks`` — GET / POST ``{url, events, description}``; ``webhooks/<id>`` GET / PATCH
  (events, description, url) / DELETE; ``/secret`` GET reveals the signing secret; ``/rotate``,
  ``/test``, ``/enable`` (resends 72 h), ``/disable`` POST; ``/deliveries`` GET the log (newest
  first, ``?event_id=``); ``/deliveries/<id>`` GET one with the signed request it sent;
  ``/deliveries/<id>/redeliver`` POST (same event id).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework import status as http
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import health, webhooks
from .events import EVENT_TYPES, SUBSCRIBABLE
from .models import (
    ApiKey,
    ApiRequestLog,
    GrantKind,
    KeyMode,
    OAuthClient,
    WebhookDelivery,
    WebhookEndpoint,
)
from .scopes import SCOPES

MANAGE = "organisation.settings.manage"
STATUS_CLASSES = {"2xx": (200, 299), "3xx": (300, 399), "4xx": (400, 499), "5xx": (500, 599)}


class RequestLogSerializer(serializers.ModelSerializer[ApiRequestLog]):
    id = serializers.UUIDField(source="public_id", read_only=True)

    class Meta:
        model = ApiRequestLog
        fields = (
            "id", "created_at", "credential_kind", "credential_id", "credential_name", "method",
            "path", "status_code", "latency_ms", "request_id",
        )  # fmt: skip
        read_only_fields = fields


def _limit(request: Request) -> int:
    try:
        return max(1, min(200, int(request.query_params.get("limit", 50))))
    except ValueError:
        raise ValidationError({"limit": [_("Enter a number from 1 to 200.")]}) from None


class RequestLogView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_request_log",
        summary="Public API calls of the organisation's credentials (30 days, no bodies)",
        parameters=[
            OpenApiParameter("credential", str),
            OpenApiParameter("status", str, enum=list(STATUS_CLASSES)),
            OpenApiParameter("before", str),
            OpenApiParameter("limit", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = ApiRequestLog.objects.all()
        params = request.query_params
        if params.get("credential"):
            rows = rows.filter(credential_id=params["credential"])
        band = params.get("status")
        if band:
            if band not in STATUS_CLASSES:
                raise ValidationError({"status": [_("Use 2xx, 3xx, 4xx or 5xx.")]})
            low, high = STATUS_CLASSES[band]
            rows = rows.filter(status_code__gte=low, status_code__lte=high)
        if params.get("before"):
            moment = parse_datetime(params["before"])
            if moment is None:
                raise ValidationError({"before": [_("Enter a date and time (ISO 8601).")]})
            rows = rows.filter(created_at__lt=moment)
        limit = _limit(request)
        page = list(rows.order_by("-created_at", "-pk")[: limit + 1])
        more = len(page) > limit
        page = page[:limit]
        return Response(
            {
                "results": RequestLogSerializer(page, many=True).data,
                "has_more": more,
                "next_before": page[-1].created_at.isoformat() if more and page else None,
            }
        )


# ---- scopes (picker grouped by product) -------------------------------------------------------


def _in_package(organisation: Any) -> set[str]:
    from numo9.entitlements.cache import entitlements_for

    return set(entitlements_for(organisation).products)


def scope_groups(organisation: Any) -> list[dict[str, Any]]:
    from numo9.catalogue.texts import product_name

    included = _in_package(organisation)
    groups: dict[str, dict[str, Any]] = {}
    for scope in SCOPES.values():
        group = groups.setdefault(
            scope.product,
            {
                "product": scope.product,
                "product_name": product_name(scope.product),
                "in_package": scope.product in included,
                "scopes": [],
            },
        )
        group["scopes"].append(
            {
                "name": scope.name,
                "label": str(scope.label),
                "description": str(scope.description),
                "access": scope.access,
            }
        )
    return list(groups.values())


def _check_products(organisation: Any, scopes: list[str]) -> None:
    included = _in_package(organisation)
    missing = sorted({SCOPES[s].product for s in scopes if s in SCOPES} - included)
    if missing:
        from numo9.catalogue.texts import product_name

        raise ValidationError(
            {
                "scopes": [
                    serializers.ErrorDetail(
                        _("Not in your package: %(products)s.")
                        % {"products": ", ".join(product_name(p) for p in missing)},
                        code="public_api.key.product_not_in_package",
                    )
                ]
            }
        )


class ScopesView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_scopes", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response({"results": scope_groups(current_org())})


# ---- API keys ----------------------------------------------------------------------------------


def _person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"id": str(user.public_id), "name": user.name or user.email}


def key_body(key: ApiKey) -> dict[str, Any]:
    return {
        "id": str(key.public_id),
        "name": key.name,
        "prefix": key.display_prefix,
        "scopes": list(key.scopes),
        "mode": key.mode,
        "active": key.is_active,
        "created_at": key.created_at.isoformat(),
        "created_by": _person(key.created_by),
        "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
        "expires_at": key.expires_at.isoformat() if key.expires_at else None,
        "revoked_at": key.revoked_at.isoformat() if key.revoked_at else None,
    }


class KeyIn(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=100)
    scopes = serializers.ListField(child=serializers.CharField(max_length=40), allow_empty=False)
    mode = serializers.ChoiceField(choices=KeyMode.choices, default=KeyMode.LIVE)
    expires_at = serializers.DateTimeField(required=False, allow_null=True, default=None)


class ConfirmIn(serializers.Serializer[Any]):
    confirm = serializers.CharField(allow_blank=True)


def _confirm(request: Request, expected: str) -> None:
    payload = ConfirmIn(data=request.data)
    payload.is_valid(raise_exception=True)
    if payload.validated_data["confirm"].strip() != expected.strip():
        raise ValidationError(
            {
                "confirm": [
                    serializers.ErrorDetail(
                        _("Type the name exactly to confirm."), code="public_api.confirm_mismatch"
                    )
                ]
            }
        )


def _key(public_id: Any) -> ApiKey:
    found: ApiKey | None = ApiKey.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


class KeyListView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_keys_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        rows = ApiKey.objects.filter(deleted_at__isnull=True).select_related("created_by")
        return Response({"results": [key_body(k) for k in rows.order_by("-created_at", "pk")]})

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_keys_create",
        summary="Create an API key — the plain key is in this response only",
        request=KeyIn,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .sandbox import is_sandbox

        payload = KeyIn(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        organisation = current_org()
        mode = KeyMode.TEST if is_sandbox(organisation) else KeyMode.LIVE
        if data["mode"] != mode:
            raise ValidationError(
                {
                    "mode": [
                        serializers.ErrorDetail(
                            _("Test keys work only in a sandbox organisation; live keys never do."),
                            code="public_api.key.mode",
                        )
                    ]
                }
            )
        _check_products(organisation, data["scopes"])
        try:
            key, plain = ApiKey.issue(
                organisation,
                name=data["name"],
                scopes=data["scopes"],
                mode=mode,
                created_by=request.user,
                expires_at=data["expires_at"],
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response({**key_body(key), "key": plain}, status=http.HTTP_201_CREATED)


class KeyRevokeView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_keys_revoke",
        summary="Revoke a key now (type its name to confirm)",
        request=ConfirmIn,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        key = _key(public_id)
        _confirm(request, key.name)
        key.revoke(request.user)
        return Response(key_body(key))


# ---- OAuth apps --------------------------------------------------------------------------------


def app_body(client: OAuthClient) -> dict[str, Any]:
    application = client.application
    return {
        "id": str(client.public_id),
        "name": client.name,
        "grant": client.grant,
        "client_id": application.client_id if application is not None else None,
        "scopes": list(client.scopes),
        "redirect_uris": client.redirect_uris.split(),
        "active": client.is_active,
        "created_at": client.created_at.isoformat(),
        "disabled_at": client.disabled_at.isoformat() if client.disabled_at else None,
    }


class AppIn(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=100)
    grant = serializers.ChoiceField(choices=GrantKind.choices)
    scopes = serializers.ListField(child=serializers.CharField(max_length=40), allow_empty=False)
    redirect_uris = serializers.ListField(
        child=serializers.CharField(max_length=500), required=False, default=list
    )


def _app(public_id: Any) -> OAuthClient:
    found: OAuthClient | None = OAuthClient.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


class AppListView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_apps_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        rows = OAuthClient.objects.filter(deleted_at__isnull=True).select_related("application")
        return Response({"results": [app_body(c) for c in rows.order_by("-created_at", "pk")]})

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_apps_create",
        summary="Register an OAuth app — a client-credentials secret is in this response only",
        request=AppIn,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .oauth import register

        payload = AppIn(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        organisation = current_org()
        _check_products(organisation, data["scopes"])
        try:
            client, secret = register(
                organisation,
                name=data["name"],
                grant=data["grant"],
                scopes=data["scopes"],
                redirect_uris=data["redirect_uris"],
                created_by=request.user,
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response({**app_body(client), "client_secret": secret}, status=201)


class AppDisableView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_apps_disable",
        summary="Disable an OAuth app and revoke its tokens (type its name to confirm)",
        request=ConfirmIn,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .oauth import disable

        client = _app(public_id)
        _confirm(request, client.name)
        disable(client)
        client.refresh_from_db()
        return Response(app_body(client))


# ---- webhooks ----------------------------------------------------------------------------------


def endpoint_body(endpoint: WebhookEndpoint) -> dict[str, Any]:
    return {
        "id": str(endpoint.public_id),
        "url": endpoint.url,
        "description": endpoint.description,
        "events": list(endpoint.events),
        "status": endpoint.status,
        "failure_count": endpoint.failure_count,
        "failing_since": endpoint.failing_since.isoformat() if endpoint.failing_since else None,
        "last_success_at": (
            endpoint.last_success_at.isoformat() if endpoint.last_success_at else None
        ),
        "disabled_at": endpoint.disabled_at.isoformat() if endpoint.disabled_at else None,
        "disabled_reason": endpoint.disabled_reason,
        "rotating_until": (
            endpoint.previous_secret_expires_at.isoformat()
            if endpoint.previous_secret and endpoint.previous_secret_expires_at
            else None
        ),
        "created_at": endpoint.created_at.isoformat(),
    }


def delivery_body(row: WebhookDelivery, detail: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": str(row.public_id),
        "event_id": str(row.event_id),
        "event_type": row.event_type,
        "attempt": row.attempt,
        "status": row.status,
        "manual": row.manual,
        "scheduled_at": row.scheduled_at.isoformat(),
        "attempted_at": row.attempted_at.isoformat() if row.attempted_at else None,
        "status_code": row.status_code,
        "latency_ms": row.latency_ms,
        "error": row.error,
    }
    if detail:
        from .delivery import encode, envelope

        event = row.outbox_event
        body["request_body"] = encode(envelope(event)).decode() if event is not None else None
        body["response_excerpt"] = row.response_excerpt
    return body


class EndpointIn(serializers.Serializer[Any]):
    url = serializers.CharField(max_length=2000)
    events = serializers.ListField(child=serializers.CharField(max_length=60), allow_empty=False)
    description = serializers.CharField(max_length=200, allow_blank=True, required=False)


def _endpoint(public_id: Any) -> WebhookEndpoint:
    found: WebhookEndpoint | None = WebhookEndpoint.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


class WebhookEventsView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_webhook_events", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response(
            {
                "results": [
                    {
                        "type": name,
                        "label": str(EVENT_TYPES[name].label),
                        "description": str(EVENT_TYPES[name].description),
                    }
                    for name in SUBSCRIBABLE
                ]
            }
        )


class EndpointListView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_webhooks_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        rows = WebhookEndpoint.objects.filter(deleted_at__isnull=True).order_by("-created_at")
        return Response({"results": [endpoint_body(e) for e in rows]})

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_webhooks_create",
        summary="Add a webhook endpoint — the signing secret is in this response",
        request=EndpointIn,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        payload = EndpointIn(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        try:
            endpoint = webhooks.create_endpoint(
                current_org(),
                url=data["url"],
                events=data["events"],
                description=data.get("description", ""),
                created_by=request.user,
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response({**endpoint_body(endpoint), "secret": endpoint.secret}, status=201)


class EndpointDetailView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_webhooks_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(endpoint_body(_endpoint(public_id)))

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_webhooks_update",
        request=EndpointIn(partial=True),
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        endpoint = _endpoint(public_id)
        payload = EndpointIn(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        for field, value in payload.validated_data.items():
            setattr(endpoint, field, value.strip() if isinstance(value, str) else value)
        try:
            endpoint.save()
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(endpoint_body(endpoint))

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_webhooks_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        endpoint = _endpoint(public_id)
        with transaction.atomic():
            endpoint.soft_delete()
            WebhookDelivery.objects.filter(endpoint=endpoint, status="pending").update(
                status="abandoned", error="Endpoint removed."
            )
        return Response(status=http.HTTP_204_NO_CONTENT)


class EndpointSecretView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_webhooks_secret", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.audit import service as audit

        endpoint = _endpoint(public_id)
        audit.record("public_api.webhook.secret_revealed", obj=endpoint, actor=request.user)
        return Response({"secret": endpoint.secret})


class EndpointActionView(APIView):
    """POST ``rotate`` / ``test`` / ``enable`` / ``disable`` (``action`` from the URL)."""

    required_feature = CORE
    action = ""

    @requires_permission(MANAGE)
    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        endpoint = _endpoint(public_id)
        if self.action == "rotate":
            secret = webhooks.rotate_secret(endpoint)
            return Response({**endpoint_body(endpoint), "secret": secret})
        if self.action == "test":
            row = webhooks.send_test_event(endpoint, request.user)
            return Response(delivery_body(row, detail=True))
        if self.action == "enable":
            scheduled = health.enable(endpoint)
            return Response({**endpoint_body(endpoint), "resent": scheduled})
        health.disable(endpoint, "Disabled by a person.", notify=False)
        return Response(endpoint_body(endpoint))


class DeliveryListView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_webhook_deliveries",
        parameters=[OpenApiParameter("event_id", str), OpenApiParameter("limit", int)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        endpoint = _endpoint(public_id)
        rows = WebhookDelivery.objects.filter(endpoint=endpoint)
        if request.query_params.get("event_id"):
            rows = rows.filter(event_id=request.query_params["event_id"])
        page = rows.order_by("-scheduled_at", "-pk")[: _limit(request)]
        return Response({"results": [delivery_body(r) for r in page]})


def _delivery(endpoint: WebhookEndpoint, public_id: Any) -> WebhookDelivery:
    found: WebhookDelivery | None = (
        WebhookDelivery.objects.filter(endpoint=endpoint, public_id=public_id)
        .select_related("outbox_event__organisation")
        .first()
    )
    if found is None:
        raise NotFound
    return found


class DeliveryDetailView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_webhook_delivery", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any, delivery_id: Any) -> Response:
        return Response(delivery_body(_delivery(_endpoint(public_id), delivery_id), detail=True))


class RedeliverView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_webhook_redeliver",
        summary="Send the event again now (same event id)",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any, delivery_id: Any) -> Response:
        row = _delivery(_endpoint(public_id), delivery_id)
        try:
            made = webhooks.redeliver(row, request.user)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(delivery_body(made, detail=True))


# ---- developer sandbox (T29) -------------------------------------------------------------------


def sandbox_body(found: Any, plain: str | None = None) -> dict[str, Any]:
    organisation = found.organisation if hasattr(found, "organisation") else found
    return {
        "organisation": {"id": str(organisation.public_id), "name": organisation.name},
        "created_at": organisation.created_at.isoformat(),
        "key": plain,
    }


class SandboxView(APIView):
    """GET the signed-in developer's sandbox (404 when none); POST creates it with a test-mode
    key returned once (an existing sandbox is returned without a key)."""

    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(operation_id="developers_sandbox_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        from .sandbox import sandbox_of

        found = sandbox_of(request.user)
        if found is None:
            raise NotFound
        return Response(sandbox_body(found))

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="developers_sandbox_create",
        summary="Create my API sandbox (demo data, test-mode key shown once)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .sandbox import create_sandbox

        made = create_sandbox(request.user, current_org())
        return Response(
            sandbox_body(made.organisation, made.plain_key),
            status=http.HTTP_201_CREATED if made.created else http.HTTP_200_OK,
        )
