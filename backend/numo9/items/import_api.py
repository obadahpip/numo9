"""Item import and export endpoints (H-01-T21), under ``/api/v1/o/<org>/inventory/``.

- ``POST inventory/items/import`` (multipart): ``file`` (CSV or XLSX), ``columns`` (JSON
  ``{header: field}``; omitted → the suggested mapping), ``apply`` (``true`` imports; otherwise a
  dry run). Answers the headers, the mapping used, the fields, the totals and every row's action,
  changes and reasons. Nothing is written by a dry run.
- ``GET inventory/items/export?kind=csv|xlsx`` — the items matching the list filters (``type``,
  ``category``, ``status``, ``q``), in the import's columns.

Feature ``accounting.items_basic.read`` / ``.write`` (tracked rows need the Inventory product to
be saved: the item's own rule); permissions ``inventory.items.view`` / ``.manage``.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.imports.mapping import as_columns, suggest
from numo9.imports.parser import parse_file
from numo9.rbac.drf import requires_permission

from .api import READ, WRITE, filtered
from .importing import ITEM_IMPORT, export_csv, export_xlsx, import_items
from .models import Item
from .permissions import ITEMS_MANAGE, ITEMS_VIEW

MAX_ROWS = 10_000


def _report(report: Any) -> dict[str, Any]:
    return {
        "applied": report.applied,
        "counts": report.counts,
        "rows": [
            {
                "row": r.row,
                "key": r.key,
                "action": r.action.value,
                "label": r.label,
                "changes": r.changes,
                "errors": [
                    {"field": e.field, "code": e.code, "message": e.message} for e in r.errors
                ],
            }
            for r in report.rows
        ],
    }


class ItemImportView(APIView):
    queryset = Item._base_manager.none()
    parser_classes = [MultiPartParser]

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_items_import",
        summary="Import items from CSV/XLSX: dry run (default) or apply",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": [_("Choose a CSV or Excel file.")]})
        try:
            sheet = parse_file(upload.read(), upload.name or "items.csv").sheet
        except DjangoValidationError as error:
            raise ValidationError({"file": list(error.messages)}) from None
        if len(sheet.rows) > MAX_ROWS:
            raise ValidationError(
                {"file": [_("Import at most %(max)d items at a time.") % {"max": MAX_ROWS}]}
            )
        form: Any = request.data
        raw = form.get("columns")
        if raw:
            try:
                columns = json.loads(raw)
            except ValueError:
                raise ValidationError({"columns": [_("The mapping isn't readable.")]}) from None
        else:
            columns = as_columns(suggest(ITEM_IMPORT.key, sheet.headers))
        apply = str(form.get("apply", "")).lower() in ("1", "true", "yes")
        try:
            report = import_items(
                sheet, columns, apply=apply, actor=request.user, filename=upload.name or ""
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(
            {
                "headers": list(sheet.headers),
                "columns": columns,
                "fields": [
                    {"key": f.key, "label": str(f.label), "match_key": f.match_key}
                    for f in ITEM_IMPORT.fields
                ],
                **_report(report),
            }
        )


class ItemExportView(APIView):
    queryset = Item._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_items_export",
        summary="Export the items (the list's filters) as CSV or XLSX, in the import's columns",
        parameters=[OpenApiParameter("kind", str, enum=["csv", "xlsx"])],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> HttpResponse:
        kind = request.query_params.get("kind") or "csv"
        if kind not in ("csv", "xlsx"):
            raise ValidationError({"kind": [_("Use csv or xlsx.")]})
        items = filtered(request.query_params).select_related(
            "sales_account", "purchase_account", "inventory_account", "cogs_account"
        )
        if kind == "xlsx":
            body = export_xlsx(items)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            body, mime = export_csv(items), "text/csv; charset=utf-8"
        response = HttpResponse(body, content_type=mime)
        response["Content-Disposition"] = f'attachment; filename="items.{kind}"'
        return response
