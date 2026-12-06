"""Pay-run summaries, read only (W-01-T17, N-02): run totals and head count — **no** worker
names, SIN, bank details or per-employee amounts ever leave through the public API."""

from __future__ import annotations

from typing import Any

from django.db.models import Count, Q, QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.payroll.run_models import PayRun, PayRunStatus
from numo9.rbac.drf import requires_permission

from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, money, one, page_of

READ, VIEW = "payroll.core.read", "payroll.runs.view"
FILTERS = Filters(statuses={value: Q(status=value) for value in PayRunStatus.values})

#: Every field of a pay-run summary — the security test checks nothing else is ever added.
FIELDS = (
    "id",
    "number",
    "run_type",
    "status",
    "period_start",
    "period_end",
    "pay_date",
    "employees",
    "gross",
    "benefits",
    "employee_deductions",
    "employer_contributions",
    "net",
    "posted_at",
    "journal_id",
    "updated_at",
)


class PayRunSummarySerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.CharField()
    run_type = serializers.CharField()
    status = serializers.ChoiceField(choices=PayRunStatus.choices)
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    pay_date = serializers.DateField()
    employees = serializers.IntegerField()
    gross = serializers.CharField()
    benefits = serializers.CharField()
    employee_deductions = serializers.CharField()
    employer_contributions = serializers.CharField()
    net = serializers.CharField()
    posted_at = serializers.DateTimeField(allow_null=True)
    journal_id = serializers.UUIDField(allow_null=True)
    updated_at = serializers.DateTimeField()


def pay_run_body(run: PayRun) -> dict[str, Any]:
    body = {
        "id": str(run.public_id),
        "number": run.number,
        "run_type": run.run_type,
        "status": run.status,
        "period_start": run.period_start.isoformat(),
        "period_end": run.period_end.isoformat(),
        "pay_date": run.pay_date.isoformat(),
        "employees": int(getattr(run, "employee_count", 0) or 0),
        "gross": money(run.gross),
        "benefits": money(run.benefits),
        "employee_deductions": money(run.employee_deductions),
        "employer_contributions": money(run.employer_contributions),
        "net": money(run.net),
        "posted_at": run.posted_at.isoformat() if run.posted_at else None,
        "journal_id": str(run.journal.public_id) if run.journal_id and run.journal else None,
        "updated_at": run.updated_at.isoformat(),
    }
    return {key: body[key] for key in FIELDS}


def _rows() -> QuerySet[PayRun]:
    rows: QuerySet[PayRun] = (
        PayRun.objects.filter(deleted_at__isnull=True)
        .select_related("journal")
        .annotate(employee_count=Count("lines", distinct=True))
    )
    return rows


class PayRunList(PublicAPIView):
    queryset = PayRun._base_manager.none()
    required_scope = "payroll:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="pay_runs_list",
        summary="Pay-run summaries (totals only — no employee data)",
        parameters=list_parameters(list(PayRunStatus.values)),
        responses={200: page_of(PayRunSummarySerializer, "PayRunSummary")},
        tags=["Payroll"],
    )
    def get(self, request: Request) -> Response:
        return paginate(request, _rows(), pay_run_body, FILTERS)


class PayRunDetail(PublicAPIView):
    queryset = PayRun._base_manager.none()
    required_scope = "payroll:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="pay_runs_get",
        summary="One pay-run summary",
        responses={200: PayRunSummarySerializer},
        tags=["Payroll"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(pay_run_body(one(_rows(), public_id)))
