"""Sheets API (L-01-T13), under ``/api/v1/o/<org>/``.

- ``sheets`` — ``GET`` the working papers (``q`` name contains, ``period`` YYYY-MM overlapping the
  workbook's period, ``tag``, ``template``: ``blank`` or a template name), newest first, with every
  tag and template in use for the filters; ``POST`` a workbook (``name``, ``period_start``,
  ``period_end``, ``tags``) with its first tab;
- ``sheets/<id>`` — ``GET`` the workbook with its tabs; ``PATCH`` name, period, tags; ``DELETE``
  (soft);
- ``sheets/<id>/tabs`` — ``GET`` the tabs; ``POST`` a tab (``name``);
- ``sheets/<id>/tabs/<tab>`` — ``GET`` the tab's cells, version and the server's formula values of
  the whole workbook; ``PATCH`` ``name`` (formulas naming the tab are rewritten), ``position``,
  ``frozen_rows`` / ``frozen_cols``, ``col_widths``; ``DELETE`` (soft; 409 ``sheets.sheet.last``
  for the last tab);
- ``sheets/<id>/tabs/<tab>/patch`` — ``POST`` ``{base_version, changes: [{cell, set, force}]}``:
  autosave (``numo9.sheets.patching``) — 400 ``sheets.patch.invalid`` with every problem, 409
  ``sheets.patch.version`` / ``sheets.workbook.read_only``;
- ``sheets/<id>/tabs/<tab>/changes`` — ``GET`` ``since``: the cells changed after that version.

Feature keys ``accounting.sheets.read`` / ``.write`` (part of Accounting: a package without it gets
the 402 naming Accounting). Permissions ``accounting.sheets.view`` / ``.manage``. Another
organisation's workbook or tab is a 404.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .accounts import needs_chart, show_cells
from .cells import MAX_COLS, MAX_ROWS
from .ledger import Chart
from .models import CellData, SheetsError, Workbook, Worksheet
from .patching import PatchError, apply_patch, changes_since
from .permissions import SHEETS_MANAGE, SHEETS_VIEW
from .recalc import formula_values
from .tabs import delete_tab, move_tab, refresh_values, rename_tab

READ = "accounting.sheets.read"
WRITE = "accounting.sheets.write"
CONFLICT_CODES = frozenset(
    {"sheets.workbook.read_only", "sheets.patch.version", "sheets.sheet.last"}
)


def _workbook(public_id: Any) -> Workbook:
    found: Workbook | None = (
        Workbook.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("organisation", "updated_by")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no such sheet."))
    return found


def _tab(workbook_id: Any, public_id: Any) -> Worksheet:
    found: Worksheet | None = (
        Worksheet.objects.filter(
            public_id=public_id,
            workbook__public_id=workbook_id,
            deleted_at__isnull=True,
            workbook__deleted_at__isnull=True,
        )
        .select_related("workbook", "workbook__organisation")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no such tab."))
    return found


def _refused(error: DjangoValidationError) -> Response:
    if isinstance(error, PatchError):
        return Response(
            {
                "code": "sheets.patch.invalid",
                "detail": error.messages[0],
                "problems": error.problems,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    codes = [item.code for items in getattr(error, "error_dict", {}).values() for item in items]
    for code in codes:
        if code in CONFLICT_CODES:
            return Response(
                {"code": code, "detail": " ".join(error.messages)},
                status=status.HTTP_409_CONFLICT,
            )
    raise drf_errors(error)


def _person(user: Any) -> str | None:
    if user is None:
        return None
    return str(getattr(user, "name", "") or getattr(user, "email", "")) or None


def shown(sheet: Worksheet, cells: dict[str, Any]) -> dict[str, Any]:
    """Cells as a reader sees them: ledger formulas with the accounts' current codes (L-02-T03)."""
    if not needs_chart(cells):
        return cells
    return show_cells(cells, Chart(sheet.organisation))


def tab_body(sheet: Worksheet) -> dict[str, Any]:
    return {
        "id": str(sheet.public_id),
        "name": sheet.name,
        "position": sheet.position,
        "frozen_rows": sheet.frozen_rows,
        "frozen_cols": sheet.frozen_cols,
        "col_widths": sheet.col_widths,
    }


def workbook_body(workbook: Workbook, tabs: list[Worksheet] | None = None) -> dict[str, Any]:
    tabs = tabs if tabs is not None else list(workbook.live_sheets())
    return {
        "id": str(workbook.public_id),
        "name": workbook.name,
        "period_start": workbook.period_start,
        "period_end": workbook.period_end,
        "tags": workbook.tags,
        "template_origin": workbook.template_origin,
        "version": workbook.version,
        "read_only": workbook.read_only,
        "updated_at": workbook.updated_at,
        "updated_by": _person(workbook.updated_by),
        "url": f"/o/{workbook.organisation.public_id}/accounting/sheets/{workbook.public_id}",
        "tabs": [tab_body(t) for t in tabs],
    }


class WorkbookSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    period_start = serializers.DateField(required=False, allow_null=True)
    period_end = serializers.DateField(required=False, allow_null=True)
    tags = serializers.ListField(
        child=serializers.CharField(allow_blank=True, max_length=80), required=False, max_length=50
    )


class TabSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=80, required=False)
    position = serializers.IntegerField(min_value=0, required=False)
    frozen_rows = serializers.IntegerField(min_value=0, max_value=MAX_ROWS, required=False)
    frozen_cols = serializers.IntegerField(min_value=0, max_value=MAX_COLS, required=False)
    col_widths = serializers.DictField(child=serializers.IntegerField(), required=False)


class PatchSerializer(serializers.Serializer[Any]):
    base_version = serializers.IntegerField(min_value=0)
    changes = serializers.ListField(child=serializers.DictField(), max_length=20_000)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any, partial: bool = False) -> Any:
    incoming = serializer(data=data, partial=partial)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _user(request: Request) -> Any:
    return request.user if request.user.is_authenticated else None


LIST_PARAMETERS = [
    OpenApiParameter("q", OpenApiTypes.STR, description="Name contains"),
    OpenApiParameter("period", OpenApiTypes.STR, description="YYYY-MM overlapping the period"),
    OpenApiParameter("tag", OpenApiTypes.STR),
    OpenApiParameter("template", OpenApiTypes.STR, description="'blank' or a template name"),
]


class WorkbookListView(APIView):
    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="sheets_list", parameters=LIST_PARAMETERS, responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        live = Workbook.objects.filter(deleted_at__isnull=True)
        all_tags = sorted(
            {t for tags in live.values_list("tags", flat=True) for t in tags}, key=str.lower
        )
        templates = sorted(
            {t for t in live.values_list("template_origin", flat=True) if t}, key=str.lower
        )
        rows = live.select_related("organisation", "updated_by").annotate(
            tab_count=Count("sheets", filter=Q(sheets__deleted_at__isnull=True))
        )
        if q := (params.get("q") or "").strip():
            rows = rows.filter(name__icontains=q)
        if period := params.get("period"):
            try:
                start = dt.date.fromisoformat(f"{period}-01")
            except ValueError:
                raise ValidationError({"period": [_("Use a month like 2026-12.")]}) from None
            end = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(1)
            rows = rows.filter(period_start__lte=end, period_end__gte=start)
        template = (params.get("template") or "").strip()
        if template == "blank":
            rows = rows.filter(template_origin="")
        elif template:
            rows = rows.filter(template_origin__iexact=template)
        found = list(rows.order_by("-updated_at", "name"))
        if tag := (params.get("tag") or "").strip().lower():
            found = [w for w in found if tag in (t.lower() for t in w.tags)]
        return Response(
            {
                "results": [
                    {**workbook_body(w, []), "tab_count": getattr(w, "tab_count", 0)} for w in found
                ],
                "count": len(found),
                "tags": all_tags,
                "templates": templates,
            }
        )

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_create",
        request=WorkbookSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(WorkbookSerializer, request.data)
        try:
            workbook = Workbook.create(
                current_org(),
                name=data.get("name", ""),
                created_by=_user(request),
                period_start=data.get("period_start"),
                period_end=data.get("period_end"),
                tags=data.get("tags", []),
            )
        except DjangoValidationError as error:
            return _refused(error)
        return Response(workbook_body(workbook), status=201)


class WorkbookDetailView(APIView):
    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="sheets_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(workbook_body(_workbook(public_id)))

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_update",
        request=WorkbookSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        workbook = _workbook(public_id)
        data = _valid(WorkbookSerializer, request.data, partial=True)
        for name in ("name", "period_start", "period_end", "tags"):
            if name in data:
                setattr(workbook, name, data[name])
        workbook.updated_by = _user(request)
        try:
            workbook.save()
        except DjangoValidationError as error:
            return _refused(error)
        return Response(workbook_body(workbook))

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="sheets_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _workbook(public_id).soft_delete()
        return Response(status=204)


class TabListView(APIView):
    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="sheets_tabs_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        workbook = _workbook(public_id)
        return Response({"results": [tab_body(t) for t in workbook.live_sheets()]})

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_tabs_create",
        request=TabSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        workbook = _workbook(public_id)
        data = _valid(TabSerializer, request.data)
        try:
            with transaction.atomic():
                sheet = Worksheet.add(workbook, data.get("name", ""), created_by=_user(request))
                Workbook._base_manager.filter(pk=workbook.pk).update(version=workbook.version + 1)
                refresh_values(workbook)  # formulas that named a tab of this name come back
        except DjangoValidationError as error:
            return _refused(error)
        return Response(tab_body(sheet), status=201)


class TabDetailView(APIView):
    queryset = Worksheet._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="sheets_tab_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, workbook_public_id: Any, public_id: Any) -> Response:
        sheet = _tab(workbook_public_id, public_id)
        data = CellData.objects.get(worksheet=sheet)
        values = formula_values(sheet.workbook).get(sheet.name, {})
        return Response(
            {
                **tab_body(sheet),
                "version": data.version,
                "cells": shown(sheet, data.cells),
                "values": values,
            }
        )

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_tab_update",
        request=TabSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(
        self, request: Request, org: Any, workbook_public_id: Any, public_id: Any
    ) -> Response:
        sheet = _tab(workbook_public_id, public_id)
        data = _valid(TabSerializer, request.data, partial=True)
        if sheet.workbook.read_only:
            return Response(
                {"code": "sheets.workbook.read_only", "detail": _("This sheet is read-only.")},
                status=409,
            )
        try:
            with transaction.atomic():
                for name in ("frozen_rows", "frozen_cols", "col_widths"):
                    if name in data:
                        setattr(sheet, name, data[name])
                sheet.save()
                if "name" in data and data["name"] != sheet.name:
                    rename_tab(sheet, data["name"], _user(request))
                    refresh_values(sheet.workbook)
                if "position" in data:
                    move_tab(sheet, data["position"])
                    sheet.refresh_from_db()
        except DjangoValidationError as error:
            return _refused(error)
        return Response(tab_body(sheet))

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="sheets_tab_delete", responses={204: None})
    def delete(
        self, request: Request, org: Any, workbook_public_id: Any, public_id: Any
    ) -> Response:
        sheet = _tab(workbook_public_id, public_id)
        try:
            delete_tab(sheet)
            refresh_values(sheet.workbook)
        except DjangoValidationError as error:
            return _refused(error)
        return Response(status=204)


class TabPatchView(APIView):
    queryset = Worksheet._base_manager.none()

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_tab_patch",
        request=PatchSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, workbook_public_id: Any, public_id: Any) -> Response:
        sheet = _tab(workbook_public_id, public_id)
        data = _valid(PatchSerializer, request.data)
        try:
            result = apply_patch(sheet, data["base_version"], data["changes"], _user(request))
        except DjangoValidationError as error:
            return _refused(error)
        return Response(
            {
                "version": result.version,
                "applied": result.applied,
                "conflicts": [asdict(c) for c in result.conflicts],
                "remote": result.remote,
                "values": result.values,
            }
        )


class TabChangesView(APIView):
    queryset = Worksheet._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="sheets_tab_changes",
        parameters=[OpenApiParameter("since", OpenApiTypes.INT)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, workbook_public_id: Any, public_id: Any) -> Response:
        sheet = _tab(workbook_public_id, public_id)
        since = request.query_params.get("since", "0")
        if not str(since).isdigit():
            raise ValidationError({"since": [_("Give the version you have, e.g. 12.")]})
        data = CellData.objects.get(worksheet=sheet)
        values = {
            where: cell["v"]
            for where, cell in data.cells.items()
            if isinstance(cell, dict) and "f" in cell and "v" in cell
        }
        return Response(
            {
                "version": data.version,
                "cells": shown(sheet, changes_since(sheet, int(since))),
                "values": values,
            }
        )


__all__ = ["SheetsError"]
