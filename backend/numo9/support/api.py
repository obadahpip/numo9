"""Report a problem API (T-05H-T05, T06), under ``/api/v1/support/``.

- ``POST support/requests`` — any signed-in user: ``impact`` (``cant_work`` / ``wrong`` /
  ``question``), ``title``, ``description``, ``module``, ``context`` (``org`` — the organisation's
  public id, ``route``, ``app_version``, ``last_error_id``, ``user_agent``, ``locale``,
  ``viewport``) and an optional ``screenshot`` (PNG/JPEG ≤ 5 MB) — JSON or multipart (then
  ``context`` is a JSON string). Text is scrubbed of SIN, bank and card numbers; the request is
  stored, then sent to GitHub as an issue (``201`` either way: the reporter gets the number even
  when GitHub is down). The organisation must be one the user can access (else ``400``
  ``support.request.unknown_org``);
- ``GET support/requests`` — the caller's own requests, newest first (*My requests*);
- ``GET support/requests/<id>`` — one of them (anyone else's answers ``404``).
"""

from __future__ import annotations

import json
from typing import Any

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import AUTHENTICATED, requires_permission

from . import services
from .models import Impact, SupportRequest


def me(request: Request) -> Any:
    """The signed-in caller (``AUTHENTICATED`` views)."""
    return request.user


class SupportContextSerializer(serializers.Serializer[Any]):
    org = serializers.UUIDField(required=False, allow_null=True)
    route = serializers.CharField(required=False, allow_blank=True, max_length=500)
    app_version = serializers.CharField(required=False, allow_blank=True, max_length=100)
    last_error_id = serializers.CharField(required=False, allow_blank=True, max_length=100)
    user_agent = serializers.CharField(required=False, allow_blank=True, max_length=500)
    locale = serializers.CharField(required=False, allow_blank=True, max_length=10)
    viewport = serializers.CharField(required=False, allow_blank=True, max_length=20)


@extend_schema_field(SupportContextSerializer)
class JsonContextField(serializers.Field[Any, Any, Any, Any]):
    """The context object — or, in a multipart form, the same object as a JSON string."""

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        if isinstance(data, str):
            try:
                data = json.loads(data or "{}")
            except json.JSONDecodeError:
                raise serializers.ValidationError("Not valid JSON.") from None
        inner = SupportContextSerializer(data=data)
        inner.is_valid(raise_exception=True)
        return dict(inner.validated_data)

    def to_representation(self, value: Any) -> Any:
        return value


class SupportRequestCreateSerializer(serializers.Serializer[Any]):
    impact = serializers.ChoiceField(choices=Impact.choices)
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, max_length=10_000)
    module = serializers.RegexField(
        r"^[a-z][a-z-]{1,38}$", required=False, allow_blank=True, max_length=40
    )
    context = JsonContextField(required=False)  # type: ignore[assignment]
    screenshot = serializers.FileField(required=False, allow_null=True)


class SupportRequestSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id")
    number = serializers.IntegerField(source="pk")
    kind = serializers.CharField()
    impact = serializers.CharField()
    severity = serializers.CharField()
    module = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField()
    status = serializers.CharField()
    has_screenshot = serializers.SerializerMethodField()
    on_github = serializers.SerializerMethodField()
    reported_at = serializers.DateTimeField()
    acknowledge_by = serializers.SerializerMethodField(
        help_text="When the team responds by (SLA clock, ET business days; T-05H-T08)."
    )
    acknowledged_at = serializers.DateTimeField(allow_null=True)
    resolved_at = serializers.DateTimeField(allow_null=True)
    closed_at = serializers.DateTimeField(allow_null=True)
    updated_at = serializers.DateTimeField()

    def get_has_screenshot(self, item: SupportRequest) -> bool:
        return bool(item.screenshot_key)

    def get_on_github(self, item: SupportRequest) -> bool:
        return item.github_number is not None

    @extend_schema_field(serializers.DateTimeField())
    def get_acknowledge_by(self, item: SupportRequest) -> str:
        from .sla import BusinessClock, for_request

        shared: dict[str, Any] = self.context  # type: ignore[assignment]
        clock = shared.setdefault("clock", BusinessClock())
        return for_request(item, clock).acknowledge_by.isoformat()


class SupportRequestListSerializer(serializers.Serializer[Any]):
    requests = SupportRequestSerializer(many=True)


class RequestListView(APIView):
    """Report a problem (POST) and My requests (GET)."""

    required_feature = CORE  # support belongs to every user, whatever the package
    queryset = SupportRequest.objects.none()  # the caller's own platform records
    parser_classes = (JSONParser, MultiPartParser, FormParser)

    @requires_permission(AUTHENTICATED)
    @extend_schema(operation_id="support_requests_list", responses=SupportRequestListSerializer)
    def get(self, request: Request) -> Response:
        mine = SupportRequest.objects.filter(reporter=me(request)).order_by("-reported_at")[:200]
        return Response(SupportRequestListSerializer({"requests": list(mine)}).data)

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="support_requests_create",
        summary="Report a problem: stored, PII scrubbed, sent to GitHub as an issue",
        request=SupportRequestCreateSerializer,
        responses={201: SupportRequestSerializer},
    )
    def post(self, request: Request) -> Response:
        data = SupportRequestCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        context = dict(values.get("context") or {})
        org_id = context.pop("org", None)
        upload = values.get("screenshot")
        item = services.create_request(
            request.user,
            impact=values["impact"],
            title=values["title"],
            description=values.get("description", ""),
            module=values.get("module", ""),
            context=context,
            org_id=org_id,
            screenshot=upload.read() if upload else None,
            screenshot_name=getattr(upload, "name", "") if upload else "",
        )
        return Response(SupportRequestSerializer(item).data, status=status.HTTP_201_CREATED)


class RequestDetailView(APIView):
    required_feature = CORE
    queryset = SupportRequest.objects.none()

    @requires_permission(AUTHENTICATED)
    @extend_schema(operation_id="support_requests_detail", responses=SupportRequestSerializer)
    def get(self, request: Request, public_id: Any) -> Response:
        item = get_object_or_404(
            SupportRequest,
            public_id=public_id,
            reporter=me(request),
        )
        return Response(SupportRequestSerializer(item).data)
