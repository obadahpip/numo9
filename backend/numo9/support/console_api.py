"""Console API of Support (T-05H-T09), under ``/api/v1/platform/support/``.

- ``GET requests`` (``platform.support.view``) — the queue: every ticket with its SLA timers
  (``sla.state`` on_track / at_risk / breached / met, the acknowledge / workaround / resolve
  deadlines and the business hours left); filters ``severity``, ``status``, ``module``, ``org``,
  ``state``, ``open=1``, ``q``; breached first;
- ``POST requests/<id>/acknowledge`` (``platform.support.manage``) — acknowledge (stops the
  clock; idempotent);
- ``GET requests/<id>/screenshot`` (``platform.support.view``) — 302 to a 5-minute signed address;
- ``GET dashboard?days=30`` (``platform.support.view``) — the SLA KPIs (``queue.kpis``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.files.storage import signed_key_url
from numo9.rbac.drf import requires_permission

from . import queue
from .models import SupportRequest
from .permissions import SUPPORT_MANAGE, SUPPORT_VIEW


class SupportClockSerializer(serializers.Serializer[Any]):
    due = serializers.DateTimeField()
    state = serializers.CharField()
    remaining_hours = serializers.FloatField(allow_null=True)
    business_hours = serializers.BooleanField()


class SupportSlaSerializer(serializers.Serializer[Any]):
    state = serializers.ChoiceField(choices=["on_track", "at_risk", "breached", "met"])
    acknowledge_by = serializers.DateTimeField()
    workaround_by = serializers.DateTimeField(allow_null=True)
    resolve_by = serializers.DateTimeField(allow_null=True)
    clocks = serializers.DictField(child=SupportClockSerializer())
    holidays_checked = serializers.BooleanField()


class SupportQueueRowSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.IntegerField()
    source = serializers.CharField()  # type: ignore[assignment]  # "source" is a Field attribute
    kind = serializers.CharField()
    severity = serializers.CharField()
    module = serializers.CharField()
    title = serializers.CharField()
    status = serializers.CharField()
    organisation = serializers.DictField(allow_null=True)
    github_number = serializers.IntegerField(allow_null=True)
    github_url = serializers.CharField()
    sync_state = serializers.CharField()
    has_screenshot = serializers.BooleanField()
    reported_at = serializers.DateTimeField()
    acknowledged_at = serializers.DateTimeField(allow_null=True)
    resolved_at = serializers.DateTimeField(allow_null=True)
    sla = SupportSlaSerializer()


class SupportQueueSerializer(serializers.Serializer[Any]):
    generated_at = serializers.DateTimeField()
    requests = SupportQueueRowSerializer(many=True)


def row(item: SupportRequest, timers: dict[str, Any]) -> dict[str, Any]:
    organisation = item.organisation
    return {
        "id": item.public_id,
        "number": item.pk,
        "source": item.source,
        "kind": item.kind,
        "severity": item.severity,
        "module": item.module,
        "title": item.title,
        "status": item.status,
        "organisation": (
            {"id": str(organisation.public_id), "name": organisation.name} if organisation else None
        ),
        "github_number": item.github_number,
        "github_url": item.github_url,
        "sync_state": item.sync_state,
        "has_screenshot": bool(item.screenshot_key),
        "reported_at": item.reported_at,
        "acknowledged_at": item.acknowledged_at,
        "resolved_at": item.resolved_at,
        "sla": timers,
    }


class QueueView(APIView):
    required_feature = CORE
    queryset = SupportRequest.objects.none()  # platform records

    @requires_permission(SUPPORT_VIEW.key)
    @extend_schema(operation_id="platform_support_queue", responses=SupportQueueSerializer)
    def get(self, request: Request) -> Response:
        now = timezone.now()
        found = queue.rows(request.query_params, now)
        return Response(
            SupportQueueSerializer(
                {"generated_at": now, "requests": [row(r["item"], r["sla"]) for r in found]}
            ).data
        )


class AcknowledgeView(APIView):
    required_feature = CORE
    queryset = SupportRequest.objects.none()

    @requires_permission(SUPPORT_MANAGE.key)
    @extend_schema(
        operation_id="platform_support_acknowledge",
        request=None,
        responses=SupportQueueRowSerializer,
    )
    def post(self, request: Request, public_id: Any) -> Response:
        from .sla import summary

        item = queue.acknowledge(
            get_object_or_404(SupportRequest, public_id=public_id), request.user
        )
        return Response(SupportQueueRowSerializer(row(item, summary(item))).data)


class ScreenshotView(APIView):
    required_feature = CORE
    queryset = SupportRequest.objects.none()

    @requires_permission(SUPPORT_VIEW.key)
    @extend_schema(operation_id="platform_support_screenshot", responses={302: None})
    def get(self, request: Request, public_id: Any) -> HttpResponseRedirect:
        item = get_object_or_404(SupportRequest, public_id=public_id)
        if not item.screenshot_key:
            raise NotFound
        extension = "png" if item.screenshot_type == "image/png" else "jpg"
        signed = signed_key_url(
            item.screenshot_key, name=f"request-{item.pk}.{extension}", mime=item.screenshot_type
        )
        return HttpResponseRedirect(signed.url)


class IntegrityResultSerializer(serializers.Serializer[Any]):
    org = serializers.CharField()
    org_name = serializers.CharField()
    check = serializers.CharField()
    status = serializers.ChoiceField(choices=["ok", "failed", "skipped", "error"])
    difference = serializers.CharField()
    details = serializers.ListField(child=serializers.DictField())


class IntegritySerializer(serializers.Serializer[Any]):
    run = serializers.IntegerField(allow_null=True)
    started_at = serializers.DateTimeField(allow_null=True)
    finished_at = serializers.DateTimeField(allow_null=True)
    organisations = serializers.IntegerField()
    failures = serializers.IntegerField()
    summary = serializers.DictField(child=serializers.DictField(child=serializers.IntegerField()))
    failing = IntegrityResultSerializer(many=True)


class IntegrityView(APIView):
    """The latest nightly integrity run (T-05H-T13): counts per check and the failing results."""

    required_feature = CORE
    queryset = SupportRequest.objects.none()

    @requires_permission(SUPPORT_VIEW.key)
    @extend_schema(operation_id="platform_support_integrity", responses=IntegritySerializer)
    def get(self, request: Request) -> Response:
        from .integrity import ERROR, FAILED, latest

        run = latest()
        body: dict[str, Any] = {
            "run": run.pk if run else None,
            "started_at": run.started_at if run else None,
            "finished_at": run.finished_at if run else None,
            "organisations": run.organisations if run else 0,
            "failures": run.failures if run else 0,
            "summary": run.summary if run else {},
            "failing": [r for r in (run.results if run else []) if r["status"] in (FAILED, ERROR)],
        }
        return Response(IntegritySerializer(body).data)


class SupportStatsSerializer(serializers.Serializer[Any]):
    due = serializers.IntegerField()
    on_time = serializers.IntegerField()
    compliance = serializers.FloatField(allow_null=True)
    median_business_hours = serializers.FloatField(allow_null=True)


class SupportModuleCountSerializer(serializers.Serializer[Any]):
    module = serializers.CharField(allow_blank=True)
    count = serializers.IntegerField()


class SupportDashboardSerializer(serializers.Serializer[Any]):
    since = serializers.DateTimeField()
    generated_at = serializers.DateTimeField()
    received = serializers.IntegerField()
    open = serializers.IntegerField()
    open_by_severity = serializers.DictField(child=serializers.IntegerField())
    breached = serializers.IntegerField()
    at_risk = serializers.IntegerField()
    acknowledge = SupportStatsSerializer()
    resolve = SupportStatsSerializer()
    by_module = SupportModuleCountSerializer(many=True)


class DashboardView(APIView):
    required_feature = CORE
    queryset = SupportRequest.objects.none()

    @requires_permission(SUPPORT_VIEW.key)
    @extend_schema(operation_id="platform_support_dashboard", responses=SupportDashboardSerializer)
    def get(self, request: Request) -> Response:
        try:
            days = min(366, max(1, int(request.query_params.get("days", 30))))
        except ValueError:
            days = 30
        now = timezone.now()
        return Response(
            SupportDashboardSerializer(queue.kpis(now - dt.timedelta(days=days), now)).data
        )
