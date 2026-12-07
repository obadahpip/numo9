"""Console API of the Operations pages (S-04-T12), mounted under ``/api/v1/``.

- ``platform/ops/test-alert`` — GET the alert drill switch; POST ``{"minutes": 1–60}`` raises the
  test alert (``NUMO9TestAlert``), DELETE clears it (``platform.ops.drill``, audited; S-04-T13);
- ``platform/ops/backups`` — GET Operations › Backups & restores (S-05-T09): last backup, PITR
  window, next scheduled runs, last verification and restore drill, retention, traffic-light
  status and recent runs (``numo9.ops.backups.status``); ``platform.ops.view``;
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
from .permissions import OPS_DRILL, OPS_VIEW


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


class TestAlertSerializer(serializers.Serializer[Any]):
    active = serializers.BooleanField()
    raised_by = serializers.CharField(allow_blank=True)
    raised_at = serializers.DateTimeField(allow_null=True)
    expires_at = serializers.DateTimeField(allow_null=True)


class TestAlertInputSerializer(serializers.Serializer[Any]):
    minutes = serializers.IntegerField(min_value=1, max_value=60, default=15)


def _drill_state() -> dict[str, Any]:
    from .drill import current

    state = current()
    if state is None:
        return {"active": False, "raised_by": "", "raised_at": None, "expires_at": None}
    return {"active": True, **state}


class TestAlertView(APIView):
    """The alert drill switch (S-04-T13): /ops/test-alert."""

    required_feature = CORE
    queryset = Incident.objects.none()  # platform switch, no tenant data

    @requires_permission(OPS_DRILL.key)
    @extend_schema(operation_id="platform_ops_test_alert", responses=TestAlertSerializer)
    def get(self, request: Request) -> Response:
        return Response(TestAlertSerializer(_drill_state()).data)

    @requires_permission(OPS_DRILL.key)
    @extend_schema(
        operation_id="platform_ops_test_alert_raise",
        summary="Raise the drill test alert (NUMO9TestAlert) for N minutes",
        request=TestAlertInputSerializer,
        responses={201: TestAlertSerializer},
    )
    def post(self, request: Request) -> Response:
        from .drill import raise_test_alert

        data = TestAlertInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        raise_test_alert(request.user, data.validated_data["minutes"])
        return Response(TestAlertSerializer(_drill_state()).data, status=201)

    @requires_permission(OPS_DRILL.key)
    @extend_schema(operation_id="platform_ops_test_alert_clear", responses={204: None})
    def delete(self, request: Request) -> Response:
        from .drill import clear_test_alert

        clear_test_alert(request.user)
        return Response(status=204)


class BackupRunSerializer(serializers.Serializer[Any]):
    kind = serializers.CharField()
    succeeded = serializers.BooleanField()
    started_at = serializers.DateTimeField()
    finished_at = serializers.DateTimeField()
    duration_seconds = serializers.IntegerField()
    size_bytes = serializers.IntegerField()
    detail = serializers.CharField(allow_blank=True)


class PitrWindowSerializer(serializers.Serializer[Any]):
    start = serializers.DateTimeField(allow_null=True, source="from")
    end = serializers.DateTimeField(allow_null=True, source="to")
    continuous = serializers.BooleanField()


class NextRunSerializer(serializers.Serializer[Any]):
    kind = serializers.CharField()
    at = serializers.DateTimeField()


class RetentionSerializer(serializers.Serializer[Any]):
    tier = serializers.CharField()
    keep = serializers.CharField()


class BackupsSerializer(serializers.Serializer[Any]):
    generated_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=["green", "amber", "red"])
    reasons = serializers.ListField(child=serializers.CharField())
    last_backup = BackupRunSerializer(allow_null=True)
    last_full = BackupRunSerializer(allow_null=True)
    last_documents = BackupRunSerializer(allow_null=True)
    last_verify = BackupRunSerializer(allow_null=True)
    last_drill = BackupRunSerializer(allow_null=True)
    pitr_window = PitrWindowSerializer()
    next_runs = NextRunSerializer(many=True)
    retention = RetentionSerializer(many=True)
    recent_runs = BackupRunSerializer(many=True)


class BackupsView(APIView):
    """Operations › Backups & restores (S-05-T09)."""

    required_feature = CORE
    queryset = Incident.objects.none()  # platform records, no tenant data

    @requires_permission(OPS_VIEW.key)
    @extend_schema(
        operation_id="platform_ops_backups",
        summary="Backup status: last backup, PITR window, next runs, last drill, retention",
        responses=BackupsSerializer,
    )
    def get(self, request: Request) -> Response:
        from .backups import status

        return Response(BackupsSerializer(status()).data)
