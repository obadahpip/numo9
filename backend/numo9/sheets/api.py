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
- ``sheets/<id>/tabs/<tab>/changes`` — ``GET`` ``since``: the cells changed after that version;
- ``sheets/<id>/refresh`` — ``POST``: Refresh all — every tab recalculated with live ledger
  values in one request (L-02-T05);
- ``sheets/<id>/ledger-status`` — ``GET`` ``version``: the ledger version now and ``stale``
  (L-02-T09);
- ``sheets/templates`` — ``GET`` the gallery; ``sheets/templates/<version>/instantiate`` —
  ``POST`` a new sheet for a period (L-03-T03);
- ``sheets/<id>/versions`` — ``GET`` the timeline, ``POST`` a save point;
  ``sheets/<id>/versions/<version>/restore`` — ``POST`` restore as a copy (L-03-T04);
- ``sheets/<id>/signoff`` — ``POST`` ``{role}`` prepared / reviewed (L-03-T05); any later change
  clears the sign-offs.

Ledger functions (L-02) are evaluated for the person making the request (``LedgerScoped``): the
cells' ``v`` in a tab read are the reader's values, with the ledger version they were computed at.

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
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from .accounts import has_ledger_calls, needs_chart, show_cells
from .cells import MAX_COLS, MAX_ROWS
from .ledger import Chart
from .ledger_functions import close_scope, current_scope, open_scope
from .locking import assert_unlocked, period_lock
from .models import (
    CellData,
    SheetsError,
    SheetVersion,
    TemplateVersion,
    TemplateVersionStatus,
    VersionReason,
    Workbook,
    Worksheet,
)
from .patching import PatchError, apply_patch, changes_since
from .permissions import SHEETS_MANAGE, SHEETS_VIEW
from .recalc import formula_values, workbook_cells
from .signoff import clear_signoffs, sign_off, signoffs
from .tabs import delete_tab, move_tab, refresh_values, rename_tab, store_values

READ = "accounting.sheets.read"
WRITE = "accounting.sheets.write"
CONFLICT_CODES = frozenset(
    {
        "sheets.workbook.read_only",
        "sheets.patch.version",
        "sheets.sheet.last",
        "sheets.signoff.self_review",
        "sheets.signoff.already",
        "sheets.signoff.not_prepared",
        "sheets.workbook.locked",
    }
)


class LedgerScoped(APIView):
    """Ledger functions (L-02) are evaluated for the person making the request: a ledger scope
    is open from the permission checks to the response (``ledger_functions.open_scope``)."""

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        organisation = current_org()
        if organisation is not None:
            self._ledger_token = open_scope(organisation, _user(request))

    def finalize_response(
        self, request: Request, response: Response, *args: Any, **kwargs: Any
    ) -> Response:
        token = self.__dict__.pop("_ledger_token", None)
        if token is not None:
            close_scope(token)
        return super().finalize_response(request, response, *args, **kwargs)


def _workbook(public_id: Any) -> Workbook:
    found: Workbook | None = (
        Workbook.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("organisation", "updated_by", "prepared_by", "reviewed_by")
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


def shown(
    sheet: Worksheet, cells: dict[str, Any], values: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Cells as a reader sees them: ledger formulas with the accounts' current codes (L-02-T03)
    and, when given, the formula values computed for this reader in ``v`` (L-02-T06: a value
    stored by someone with more permissions is never shown as such)."""
    if values:
        cells = {
            where: {**cell, "v": values[where]}
            if isinstance(cell, dict) and "f" in cell and where in values
            else cell
            for where, cell in cells.items()
        }
    if not needs_chart(cells):
        return cells
    return show_cells(cells, Chart(sheet.organisation))


def _ledger_version() -> str | None:
    scope = current_scope()
    return scope.ledger_version if scope is not None else None


def tab_body(sheet: Worksheet) -> dict[str, Any]:
    return {
        "id": str(sheet.public_id),
        "name": sheet.name,
        "position": sheet.position,
        "frozen_rows": sheet.frozen_rows,
        "frozen_cols": sheet.frozen_cols,
        "col_widths": sheet.col_widths,
    }


def workbook_body(
    workbook: Workbook, tabs: list[Worksheet] | None = None, *, lock: bool = True
) -> dict[str, Any]:
    """The workbook for the API; ``lock`` adds the period lock of the requesting person
    (L-03-T06: ``read_only`` and ``lock`` with its reason) — off in the list (one query per row)."""
    tabs = tabs if tabs is not None else list(workbook.live_sheets())
    scope = current_scope()
    period = period_lock(workbook, scope.user if scope else None) if lock else None
    return {
        "id": str(workbook.public_id),
        "name": workbook.name,
        "period_start": workbook.period_start,
        "period_end": workbook.period_end,
        "tags": workbook.tags,
        "template_origin": workbook.template_origin,
        "version": workbook.version,
        "read_only": workbook.read_only or period is not None,
        "lock": period,
        "updated_at": workbook.updated_at,
        "updated_by": _person(workbook.updated_by),
        "url": f"/o/{workbook.organisation.public_id}/accounting/sheets/{workbook.public_id}",
        "tabs": [tab_body(t) for t in tabs],
        "signoffs": signoffs(workbook),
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


class WorkbookListView(LedgerScoped):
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
        rows = live.select_related(
            "organisation", "updated_by", "prepared_by", "reviewed_by"
        ).annotate(tab_count=Count("sheets", filter=Q(sheets__deleted_at__isnull=True)))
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
                    {**workbook_body(w, [], lock=False), "tab_count": getattr(w, "tab_count", 0)}
                    for w in found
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


class WorkbookDetailView(LedgerScoped):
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
        try:
            assert_unlocked(workbook, _user(request))
        except DjangoValidationError as error:
            return _refused(error)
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
        workbook = _workbook(public_id)
        try:
            assert_unlocked(workbook, _user(request))
        except DjangoValidationError as error:
            return _refused(error)
        workbook.soft_delete()
        return Response(status=204)


class TabListView(LedgerScoped):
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
            assert_unlocked(workbook, _user(request))
            with transaction.atomic():
                sheet = Worksheet.add(workbook, data.get("name", ""), created_by=_user(request))
                Workbook._base_manager.filter(pk=workbook.pk).update(version=workbook.version + 1)
                refresh_values(workbook)  # formulas that named a tab of this name come back
                clear_signoffs(workbook, _user(request))
        except DjangoValidationError as error:
            return _refused(error)
        return Response(tab_body(sheet), status=201)


class TabDetailView(LedgerScoped):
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
                "cells": shown(sheet, data.cells, values),
                "values": values,
                "ledger_version": _ledger_version(),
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
            assert_unlocked(sheet.workbook, _user(request))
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
                if "name" in data or "position" in data:
                    clear_signoffs(sheet.workbook, _user(request))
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
            assert_unlocked(sheet.workbook, _user(request))
            delete_tab(sheet)
            refresh_values(sheet.workbook)
            clear_signoffs(sheet.workbook, _user(request))
        except DjangoValidationError as error:
            return _refused(error)
        return Response(status=204)


class TabPatchView(LedgerScoped):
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
                "signoffs_cleared": result.signoffs_cleared,
            }
        )


class TabChangesView(LedgerScoped):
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
        if any(has_ledger_calls(cell) for cell in data.cells.values()):
            values = formula_values(sheet.workbook).get(sheet.name, {})  # for this reader
        return Response(
            {
                "version": data.version,
                "cells": shown(sheet, changes_since(sheet, int(since)), values),
                "values": values,
            }
        )


class LedgerStatusView(LedgerScoped):
    """``GET sheets/<id>/ledger-status?version=…`` — the stale indicator (L-02-T09): the ledger
    version now and whether it differs from the one the browser's values were computed at."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="sheets_ledger_status",
        parameters=[OpenApiParameter("version", OpenApiTypes.STR)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        _workbook(public_id)
        current = _ledger_version()
        seen = request.query_params.get("version") or ""
        return Response({"ledger_version": current, "stale": bool(seen) and seen != current})


class WorkbookRefreshView(LedgerScoped):
    """``POST sheets/<id>/refresh`` — Refresh all (L-02-T05): one request recalculates every tab
    with live ledger values for the reader; returns each tab's formula values and the ledger
    version. The values are stored (``v``) when the reader may edit the sheet."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="sheets_refresh", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        workbook = _workbook(public_id)
        tabs = list(workbook.live_sheets())
        cells = workbook_cells(workbook)
        values = formula_values(workbook, cells)
        user = _user(request)
        if (
            not workbook.read_only
            and user is not None
            and period_lock(workbook, user) is None
            and has_perm(user, workbook.organisation, SHEETS_MANAGE.key)
        ):
            store_values(workbook, values)
        ledger_cells = sum(
            1 for tab in cells.values() for cell in tab.values() if has_ledger_calls(cell)
        )
        return Response(
            {
                "ledger_version": _ledger_version(),
                "refreshed_at": timezone.now(),
                "ledger_cells": ledger_cells,
                "tabs": [{"id": str(t.public_id), "values": values.get(t.name, {})} for t in tabs],
            }
        )


# ---- templates (L-03) ----------------------------------------------------------------------------


def _preview(content: dict[str, Any], rows: int = 6, cols: int = 4) -> list[list[str]]:
    """The first rows × columns of a template's first tab as text (gallery thumbnail)."""
    from .cells import address

    cells = (content.get("tabs") or [{}])[0].get("cells", {})
    grid: list[list[str]] = []
    for row in range(1, rows + 1):
        line = []
        for col in range(1, cols + 1):
            cell = cells.get(address(row, col))
            if isinstance(cell, dict):
                cell = cell.get("f", cell.get("v", ""))
            line.append("" if cell is None else str(cell)[:40])
        grid.append(line)
    return grid


def template_body(template: Any, version: Any) -> dict[str, Any]:
    owner = template.practice or template.organisation
    return {
        "id": str(template.public_id),
        "name": template.name,
        "description": template.description,
        "category": template.category,
        "scope": template.scope,
        "owner": str(getattr(owner, "name", "")) if owner is not None else "",
        "version": {
            "id": str(version.public_id),
            "number": version.number,
            "published_at": version.published_at,
            "notes": version.notes,
        },
        "tabs": [str(t.get("name", "")) for t in version.content.get("tabs", [])],
        "preview": _preview(version.content),
    }


class InstantiateSerializer(serializers.Serializer[Any]):
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    book = serializers.ChoiceField(choices=["accounting", "tax", "both"], default="accounting")
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)


class TemplateListView(LedgerScoped):
    """``GET sheets/templates`` — the templates this organisation may use (built-in, its
    practices', its own) with their latest published version (L-03-T03 / T08)."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="sheets_templates_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        from .builtin_templates import ensure_builtin_templates
        from .templates import available_templates

        ensure_builtin_templates()
        found = [template_body(t, v) for t, v in available_templates(current_org())]
        return Response({"results": found, "count": len(found)})


class TemplateInstantiateView(LedgerScoped):
    """``POST sheets/templates/<version>/instantiate`` — a new sheet from a published template
    version for a period and book (L-03-T03): the parameters filled, the ledger values of that
    period computed; ``unresolved`` lists placeholders the organisation can't fill."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_templates_instantiate",
        request=InstantiateSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .instantiate import instantiate
        from .templates import visible_templates

        organisation = current_org()
        version = (
            TemplateVersion.objects.filter(
                public_id=public_id,
                status=TemplateVersionStatus.PUBLISHED,
                template__in=visible_templates(organisation),
            )
            .select_related("template")
            .first()
        )
        if version is None:
            raise NotFound(_("There's no such template."))
        data = _valid(InstantiateSerializer, request.data)
        try:
            made = instantiate(
                version,
                organisation,
                period_start=data["period_start"],
                period_end=data["period_end"],
                book=data["book"],
                name=data.get("name", ""),
                user=_user(request),
            )
        except DjangoValidationError as error:
            return _refused(error)
        return Response({**workbook_body(made.workbook), "unresolved": made.unresolved}, status=201)


# ---- versions (L-03-T04) -------------------------------------------------------------------------


def version_body(version: Any) -> dict[str, Any]:
    return {
        "id": str(version.public_id),
        "number": version.number,
        "reason": version.reason,
        "note": version.note,
        "by": _person(version.created_by),
        "at": version.created_at,
        "tabs": [str(t.get("name", "")) for t in version.snapshot.get("tabs", [])],
    }


class SavePointSerializer(serializers.Serializer[Any]):
    note = serializers.CharField(max_length=400, allow_blank=True)


class VersionListView(LedgerScoped):
    """``GET sheets/<id>/versions`` — the timeline, newest first; ``POST`` a save point
    ``{note}`` (the reason, required)."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="sheets_versions_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        workbook = _workbook(public_id)
        rows = SheetVersion.objects.filter(workbook=workbook).select_related("created_by")
        return Response({"results": [version_body(v) for v in rows.order_by("-number")]})

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_versions_create",
        request=SavePointSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .versions import snapshot

        workbook = _workbook(public_id)
        data = _valid(SavePointSerializer, request.data)
        try:
            version = snapshot(
                workbook, VersionReason.SAVE_POINT, data.get("note", ""), _user(request)
            )
        except DjangoValidationError as error:
            return _refused(error)
        return Response(version_body(version), status=201)


class VersionRestoreView(LedgerScoped):
    """``POST sheets/<id>/versions/<version>/restore`` — Restore as a copy: a new workbook from
    the version; the workbook itself is untouched."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_versions_restore", request=None, responses={201: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, workbook_public_id: Any, public_id: Any) -> Response:
        from .versions import restore_copy

        workbook = _workbook(workbook_public_id)
        version = SheetVersion.objects.filter(workbook=workbook, public_id=public_id).first()
        if version is None:
            raise NotFound(_("There's no such version."))
        try:
            copy = restore_copy(version, _user(request))
        except DjangoValidationError as error:
            return _refused(error)
        return Response(workbook_body(copy), status=201)


# ---- sign-off (L-03-T05) -------------------------------------------------------------------------


class SignOffSerializer(serializers.Serializer[Any]):
    role = serializers.ChoiceField(choices=["prepared", "reviewed"])


class SignOffView(LedgerScoped):
    """``POST sheets/<id>/signoff {role}`` — Prepared by / Reviewed by (reviewer ≠ preparer:
    409 ``sheets.signoff.self_review``); each sign-off stores a version."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_signoff",
        request=SignOffSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        workbook = _workbook(public_id)
        data = _valid(SignOffSerializer, request.data)
        try:
            sign_off(workbook, data["role"], _user(request))
        except DjangoValidationError as error:
            return _refused(error)
        return Response(workbook_body(_workbook(public_id)))


# ---- XLSX import / export (L-04) -----------------------------------------------------------------


class WorkbookImportView(LedgerScoped):
    """``POST sheets/import`` (multipart ``file``) — a new sheet from an Excel workbook (L-04):
    tabs, values, formulas, formats, comments, merges, column widths, freeze panes; ``report``
    lists the unsupported formulas (values kept) and anything left out (L-04-T02). The file passes
    A-06's limits (25 MB, real XLSX content) and the virus scan first (``numo9.sheets.uploads``,
    L-04-T06)."""

    queryset = Workbook._base_manager.none()
    parser_classes = [MultiPartParser]

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="sheets_import",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .uploads import check_xlsx_content, check_xlsx_upload
        from .xlsx_io import import_xlsx

        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": [_("Choose an Excel file (.xlsx).")]})
        name = " ".join(str(upload.name or "sheet.xlsx").split())
        check_xlsx_upload(name, int(upload.size or 0))  # A-06: type, empty, 25 MB — before reading
        data = upload.read()
        check_xlsx_content(name, data)  # real size, content type, virus scan (L-04-T06)
        try:
            made = import_xlsx(current_org(), data, name, _user(request))
        except DjangoValidationError as error:
            return _refused(error)
        return Response({**workbook_body(made.workbook), "report": made.report()}, status=201)


class WorkbookExportView(LedgerScoped):
    """``GET sheets/<id>/export`` — the workbook as an Excel file (L-04-T03): formulas kept,
    ledger formulas as their value for the person exporting with the formula in a comment."""

    queryset = Workbook._base_manager.none()

    @requires_permission(SHEETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="sheets_export", responses={200: OpenApiTypes.BINARY})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        from .xlsx_io import XLSX_TYPE, export_xlsx

        content, name = export_xlsx(_workbook(public_id))
        response = HttpResponse(content, content_type=XLSX_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


__all__ = ["SheetsError"]
