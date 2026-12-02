"""Depreciation runs API (I-02-T11), under ``/api/v1/o/<org>/assets``.

- ``GET depreciation-runs`` — the runs, newest period first (status, journal and its reversal,
  total, assets, who and when, ``can_roll_back`` on the latest posted run), with ``last_run``,
  ``default_period_end`` (the last month end, the wizard's default) and ``auto_run`` (the
  organisation's monthly auto-run setting);
- ``POST depreciation-runs/preview`` ``{period_end}`` — every asset's charge to the period end
  and the totals by asset type (nothing is saved; I-02-T05);
- ``POST depreciation-runs/post`` ``{period_end}`` — post the run: 201 with the run and its
  journal (I-02-T06);
- ``GET depreciation-runs/<id>`` — a run with its lines;
- ``POST depreciation-runs/<id>/rollback`` ``{reason}`` — roll back the latest run (I-02-T08);
- ``GET`` / ``PATCH depreciation-runs/settings`` ``{auto_run}`` — the monthly auto-run (I-02-T09);
- ``GET continuity?from=&to=`` — the continuity report (I-02-T10).

Refusals of the books' state (already posted, earlier than the last run, a lock date, not the
latest run…, ``runs.CONFLICT_CODES``) answer **409** ``{code, detail}`` — the detail names the lock
("GL locked to 30 Jun 2026 …"); input refusals (not a month end, in the future, no reason) 400
``{field: [message]}`` with the rule's code. Features ``accounting.fixed_assets.read`` /
``.write`` (402 naming Accounting without them); permissions ``assets.view`` to read and
``assets.depreciate`` to preview, post, roll back and change the setting. The routes are a module
of their own (``runs_urls``) so the register's URLconf is unchanged.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org as _current_org
from numo9.tenancy.models import Organisation

from .api import READ, WRITE
from .permissions import ASSETS_DEPRECIATE, ASSETS_VIEW
from .run_models import DepreciationLine, DepreciationRun, RunStatus
from .runs import (
    CONFLICT_CODES,
    DepreciationRefused,
    RunPreview,
    journal_label,
    last_month_end,
    latest_posted,
    post_run,
    preview,
    rollback_run,
)

#: Input refusals and the field they belong to.
FIELDS = {
    "assets.depreciation.period_end": "period_end",
    "assets.depreciation.future": "period_end",
    "assets.depreciation.reason_required": "reason",
}


def money(value: Decimal | None) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def refused(error: DepreciationRefused) -> Response:
    """409 for the books' state, else the 400 field error (module docstring)."""
    code = str(error.code or "assets.depreciation.refused")
    if code in CONFLICT_CODES or code not in FIELDS:
        return Response(
            {"code": code, "detail": error.messages[0]}, status=status.HTTP_409_CONFLICT
        )
    raise ValidationError({FIELDS[code]: [serializers.ErrorDetail(error.messages[0], code=code)]})


def person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"name": user.name or user.email}


def journal_json(entry: Any) -> dict[str, Any] | None:
    if entry is None:
        return None
    return {"id": str(entry.public_id), "number": journal_label(entry), "date": entry.date}


def run_json(run: DepreciationRun, latest_id: int | None = None) -> dict[str, Any]:
    return {
        "id": str(run.public_id),
        "period_end": run.period_end,
        "period_start": run.period_start,
        "status": run.status,
        "status_label": str(run.get_status_display()),
        "source": run.source,
        "journal": journal_json(run.journal),
        "reversal_journal": journal_json(run.reversal_journal),
        "total": money(run.total),
        "asset_count": run.asset_count,
        "posted_at": run.posted_at,
        "posted_by": person(run.posted_by),
        "rolled_back_at": run.rolled_back_at,
        "rolled_back_by": person(run.rolled_back_by),
        "rollback_reason": run.rollback_reason,
        "can_roll_back": run.status == RunStatus.POSTED and run.pk == latest_id,
    }


def preview_json(result: RunPreview) -> dict[str, Any]:
    return {
        "period_end": result.period_end,
        "period_start": result.period_start,
        "total": money(result.total),
        "asset_count": len(result.lines),
        "catch_up_count": result.catch_up_count,
        "last_run": run_json(result.last_run) if result.last_run else None,
        "by_type": [
            {
                "asset_type_id": t.asset_type_public_id,
                "asset_type": t.name,
                "expense_account": {"code": t.expense_account.code, "name": t.expense_account.name},
                "accum_account": {"code": t.accum_account.code, "name": t.accum_account.name},
                "assets": t.assets,
                "amount": money(t.amount),
                "opening_accumulated": money(t.opening_accumulated),
                "closing_accumulated": money(t.closing_accumulated),
                "closing_nbv": money(t.closing_nbv),
            }
            for t in result.by_type
        ],
        "lines": [
            {
                "asset_id": line.asset_public_id,
                "number": line.number,
                "name": line.name,
                "asset_type_id": str(result.asset_types[line.asset_type_id].public_id),
                "method": line.method,
                "period_start": line.period_start,
                "period_end": line.period_end,
                "months": line.months,
                "opening_accumulated": money(line.opening_accumulated),
                "amount": money(line.amount),
                "closing_accumulated": money(line.closing_accumulated),
                "closing_nbv": money(line.closing_nbv),
                "catch_up": line.catch_up,
            }
            for line in result.lines
        ],
        "skipped": [
            {"number": number, "missing": list(fields)} for number, fields in result.skipped
        ],
    }


class PeriodSerializer(serializers.Serializer[Any]):
    period_end = serializers.DateField()


class RollbackSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, allow_blank=True)


class SettingsSerializer(serializers.Serializer[Any]):
    auto_run = serializers.BooleanField()


def current_org() -> Organisation:
    """The request's organisation (the URL's ``org``; the middleware sets it)."""
    organisation = _current_org()
    if organisation is None:
        raise NotFound()
    return organisation


def today_here() -> dt.date:
    from numo9.orgsettings.locks import local_date

    return local_date(current_org(), timezone.now())


def one_run(public_id: Any) -> DepreciationRun:
    found: DepreciationRun | None = (
        DepreciationRun.objects.filter(public_id=public_id)
        .select_related("journal", "reversal_journal", "posted_by", "rolled_back_by")
        .first()
    )
    if found is None:
        raise NotFound(_("That depreciation run doesn't exist."))
    return found


class RunListView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_depreciation_runs",
        summary="Depreciation runs, the last run, the default period end and the auto-run setting",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .jobs import asset_settings

        organisation = current_org()
        runs = list(
            DepreciationRun.objects.exclude(status=RunStatus.PREVIEW)
            .select_related("journal", "reversal_journal", "posted_by", "rolled_back_by")
            .order_by("-period_end", "-created_at")[:120]
        )
        latest = latest_posted(organisation)
        latest_id = latest.pk if latest else None
        return Response(
            {
                "results": [run_json(run, latest_id) for run in runs],
                "last_run": run_json(latest, latest_id) if latest else None,
                "default_period_end": last_month_end(today_here()),
                "auto_run": asset_settings(organisation).auto_run_depreciation,
            }
        )


class RunPreviewView(APIView):
    @requires_permission(ASSETS_DEPRECIATE.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_depreciation_run_preview",
        summary="Preview every asset's depreciation to a month end (nothing is saved)",
        request=PeriodSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = PeriodSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            result = preview(
                current_org(),
                incoming.validated_data["period_end"],
                today=today_here(),
                user=request.user,
            )
        except DepreciationRefused as error:
            return refused(error)
        return Response(preview_json(result))


class RunPostView(APIView):
    @requires_permission(ASSETS_DEPRECIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_depreciation_run_post",
        summary="Post the depreciation run to a month end: one journal in the accounting book",
        request=PeriodSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = PeriodSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            result = post_run(
                current_org(),
                incoming.validated_data["period_end"],
                user=request.user,
                today=today_here(),
            )
        except DepreciationRefused as error:
            return refused(error)
        run = one_run(result.run.public_id)
        return Response(run_json(run, run.pk), status=status.HTTP_201_CREATED)


class RunDetailView(APIView):
    queryset = DepreciationRun._base_manager.none()

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_depreciation_run",
        summary="A depreciation run with its lines",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        run = one_run(public_id)
        latest = latest_posted(current_org())
        lines = (
            DepreciationLine.objects.filter(run=run)
            .select_related("asset", "asset_type")
            .order_by("asset_type__name", "asset__number")
        )
        return Response(
            {
                **run_json(run, latest.pk if latest else None),
                "lines": [
                    {
                        "asset_id": str(line.asset.public_id),
                        "number": line.asset.number,
                        "name": line.asset.name,
                        "asset_type": line.asset_type.name,
                        "method": line.method,
                        "period_start": line.period_start,
                        "period_end": line.period_end,
                        "months": line.months,
                        "opening_accumulated": money(line.opening_accumulated),
                        "amount": money(line.amount),
                        "closing_accumulated": money(line.closing_accumulated),
                        "closing_nbv": money(line.closing_nbv),
                    }
                    for line in lines
                ],
            }
        )


class RunRollbackView(APIView):
    queryset = DepreciationRun._base_manager.none()

    @requires_permission(ASSETS_DEPRECIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_depreciation_run_rollback",
        summary="Roll back the latest depreciation run (reverses its journal); reason required",
        request=RollbackSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        run = one_run(public_id)  # another organisation's run is 404 before anything else
        incoming = RollbackSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            rollback_run(run, reason=incoming.validated_data["reason"], user=request.user)
        except DepreciationRefused as error:
            return refused(error)
        return Response(run_json(one_run(public_id)))


class RunSettingsView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_depreciation_settings",
        summary="The monthly depreciation auto-run setting (off by default)",
        responses={200: SettingsSerializer},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .jobs import asset_settings

        return Response({"auto_run": asset_settings(current_org()).auto_run_depreciation})

    @requires_permission(ASSETS_DEPRECIATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_depreciation_settings_update",
        summary="Turn the monthly depreciation auto-run on or off",
        request=SettingsSerializer,
        responses={200: SettingsSerializer},
    )
    def patch(self, request: Request, org: Any) -> Response:
        from .jobs import asset_settings

        incoming = SettingsSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        settings = asset_settings(current_org())
        settings.auto_run_depreciation = incoming.validated_data["auto_run"]
        settings.save()
        return Response({"auto_run": settings.auto_run_depreciation})


def parse_day(request: Request, name: str) -> dt.date | None:
    raw = request.query_params.get(name) or ""
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({name: [_("Use a date like 2026-12-31.")]}) from None


def continuity_dates(request: Request) -> tuple[dt.date, dt.date]:
    """``from`` (default: the fiscal year start of ``to``) and ``to`` (default: the last month
    end)."""
    from .continuity import default_from

    date_to = parse_day(request, "to") or last_month_end(today_here())
    date_from = parse_day(request, "from") or default_from(current_org(), date_to)
    if date_to < date_from:
        raise ValidationError({"to": [_("The end date is before the start date.")]})
    return date_from, date_to


class ContinuityView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_continuity",
        summary="Fixed-asset continuity: cost and accumulated amortization roll-forward, vs the GL",
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .continuity import continuity, continuity_json

        date_from, date_to = continuity_dates(request)
        return Response(continuity_json(continuity(current_org(), date_from, date_to)))
