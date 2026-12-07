"""Parallel-run reconciliation API (T-05-T22): upload the legacy figures as CSV, get the report.

``POST /api/v1/platform/parallel-run/gst`` — multipart ``period`` (filing period public id),
``legacy`` (CSV file), optional ``explanations`` (JSON object ``{"103": "…"}``), optional
``format=csv``. ``POST …/payroll`` — the same with ``run`` (pay run public id). Answers the report
(JSON, or CSV to download); 400 with the row and column when the file can't be read. Platform
permission ``platform.parallel_run.manage``; nothing is stored or posted.
"""

from __future__ import annotations

import json
from typing import Any

from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import requires_permission

from .parallel_run import LegacyFileError, gst_report, payroll_report
from .permissions import PARALLEL_RUN_MANAGE

MAX_BYTES = 2 * 1024 * 1024


class UploadSerializer(serializers.Serializer[Any]):
    legacy = serializers.FileField()
    explanations = serializers.CharField(required=False, allow_blank=True)
    format = serializers.ChoiceField(choices=("json", "csv"), required=False)


class GstUploadSerializer(UploadSerializer):
    period = serializers.UUIDField()


class PayrollUploadSerializer(UploadSerializer):
    run = serializers.UUIDField()


class ReportRowSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]  # a field named "label"
    numo9 = serializers.CharField()
    legacy = serializers.CharField()
    difference = serializers.CharField()
    status = serializers.ChoiceField(choices=("match", "explained", "difference"))
    explanation = serializers.CharField()


class ReportSerializer(serializers.Serializer[Any]):
    kind = serializers.CharField()
    title = serializers.CharField()
    reconciled = serializers.BooleanField()
    differences = serializers.IntegerField()
    explained = serializers.IntegerField()
    total_absolute_difference = serializers.CharField()
    rows = ReportRowSerializer(many=True)
    unmatched = serializers.ListField(child=serializers.CharField())


def _inputs(body: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
    upload = body["legacy"]
    if upload.size > MAX_BYTES:
        raise ValidationError({"legacy": [_("The file is larger than 2 MB.")]})
    raw = body.get("explanations") or "{}"
    try:
        notes = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValidationError({"explanations": [_("Send a JSON object of key → text.")]}) from error
    if not isinstance(notes, dict) or not all(isinstance(v, str) for v in notes.values()):
        raise ValidationError({"explanations": [_("Send a JSON object of key → text.")]})
    return upload.read(), {str(k): v for k, v in notes.items()}


def _answer(report: Any, fmt: str | None) -> Any:
    if fmt == "csv":
        response = HttpResponse(report.to_csv(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="parallel-run-{report.kind}.csv"'
        return response
    return Response(report.as_dict())


class GstParallelRunView(APIView):
    required_feature = CORE
    parser_classes = [MultiPartParser]

    @requires_permission(PARALLEL_RUN_MANAGE.key)
    @extend_schema(
        operation_id="platform_parallel_run_gst",
        summary="Compare a GST/HST period (lines 101–115) with the legacy return (CSV upload)",
        request={"multipart/form-data": GstUploadSerializer},
        responses=ReportSerializer,
    )
    def post(self, request: Request) -> Any:
        from numo9.tax.models import FilingPeriod

        body = GstUploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        period = FilingPeriod._base_manager.filter(public_id=body.validated_data["period"]).first()
        if period is None:
            raise NotFound
        content, notes = _inputs(body.validated_data)
        try:
            report = gst_report(period, content, notes)
        except LegacyFileError as error:
            raise ValidationError({"legacy": [str(error)]}) from error
        return _answer(report, body.validated_data.get("format"))


class PayrollParallelRunView(APIView):
    required_feature = CORE
    parser_classes = [MultiPartParser]

    @requires_permission(PARALLEL_RUN_MANAGE.key)
    @extend_schema(
        operation_id="platform_parallel_run_payroll",
        summary="Compare a pay run's register with the legacy payroll register (CSV upload)",
        request={"multipart/form-data": PayrollUploadSerializer},
        responses=ReportSerializer,
    )
    def post(self, request: Request) -> Any:
        from numo9.payroll.run_models import PayRun

        body = PayrollUploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        pay_run = PayRun._base_manager.filter(public_id=body.validated_data["run"]).first()
        if pay_run is None:
            raise NotFound
        content, notes = _inputs(body.validated_data)
        try:
            report = payroll_report(pay_run, content, notes)
        except LegacyFileError as error:
            raise ValidationError({"legacy": [str(error)]}) from error
        return _answer(report, body.validated_data.get("format"))
