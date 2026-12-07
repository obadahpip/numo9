"""Console API of the Operations pages (S-04-T12), mounted under ``/api/v1/``.

- ``platform/ops/monitoring`` — GET the production status: SLO tiles from Prometheus (value,
  target, state ok / breach / unknown), open alerts and the last 50 incidents (from Alertmanager's
  notifications), the views with the most 5xx in the last hour and the API p95 over 24 hours
  (``numo9.ops.monitoring.status``). ``platform.ops.view`` (platform owner and support).
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import requires_permission

from .models import Incident
from .permissions import OPS_VIEW


class TileSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    value = serializers.FloatField(allow_null=True)
    target = serializers.FloatField()
    unit = serializers.ChoiceField(choices=["ratio", "seconds"])
    better = serializers.ChoiceField(choices=["higher", "lower"])
    state = serializers.ChoiceField(choices=["ok", "breach", "unknown"])


class IncidentSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    alertname = serializers.CharField()
    severity = serializers.CharField()
    service = serializers.CharField()
    status = serializers.CharField()
    summary = serializers.CharField()
    metric = serializers.CharField()
    threshold = serializers.CharField()
    duration = serializers.CharField()
    runbook = serializers.CharField()
    runbook_url = serializers.CharField()
    started_at = serializers.DateTimeField()
    ended_at = serializers.DateTimeField(allow_null=True)
    notifications = serializers.IntegerField()


class TopErrorSerializer(serializers.Serializer[Any]):
    view = serializers.CharField()
    count = serializers.FloatField()


class LatencyPointSerializer(serializers.Serializer[Any]):
    t = serializers.DateTimeField()
    value = serializers.FloatField(allow_null=True)


class PrometheusStateSerializer(serializers.Serializer[Any]):
    configured = serializers.BooleanField()
    reachable = serializers.BooleanField()


class MonitoringSerializer(serializers.Serializer[Any]):
    generated_at = serializers.DateTimeField()
    prometheus = PrometheusStateSerializer()
    tiles = TileSerializer(many=True)
    alerts = IncidentSerializer(many=True)
    incidents = IncidentSerializer(many=True)
    top_errors = TopErrorSerializer(many=True)
    latency = LatencyPointSerializer(many=True)


class MonitoringView(APIView):
    """Operations › Monitoring (S-04-T12)."""

    required_feature = CORE
    queryset = Incident.objects.none()  # platform records, no tenant data

    @requires_permission(OPS_VIEW.key)
    @extend_schema(
        operation_id="platform_ops_monitoring",
        summary="Production status: SLO tiles, open alerts, incidents, top errors, latency",
        responses=MonitoringSerializer,
    )
    def get(self, request: Request) -> Response:
        from .monitoring import status

        return Response(MonitoringSerializer(status()).data)
