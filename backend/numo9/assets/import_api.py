"""Fixed-asset import endpoint (I-01-T20), under ``/api/v1/o/<org>/assets``.

- ``POST assets/import`` (multipart): ``file`` (CSV or XLSX), ``columns`` (JSON ``{header:
  field}``; omitted → the mapping suggested from the headers, English and French), ``apply``
  (``true`` imports; otherwise a **dry run** — nothing is written). Answers the headers, the
  mapping used, the fields, the totals and every row's action (create / update / unchanged /
  error) with its changes and the reasons per column (``numo9.assets.importing``).

The entity is also registered with the B-03 framework (``imports`` API: stored runs, template
download). Feature ``accounting.fixed_assets.write``; permission ``assets.manage``.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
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

from .api import WRITE
from .importing import ASSET_IMPORT, import_assets
from .models import FixedAsset
from .permissions import ASSETS_MANAGE

MAX_ROWS = 10_000


def report_json(report: Any) -> dict[str, Any]:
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


class AssetImportView(APIView):
    queryset = FixedAsset._base_manager.none()
    parser_classes = [MultiPartParser]

    @requires_permission(ASSETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_import",
        summary="Import fixed assets from CSV/XLSX: dry run (default) or apply",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": [_("Choose a CSV or Excel file.")]})
        try:
            sheet = parse_file(upload.read(), upload.name or "assets.csv").sheet
        except DjangoValidationError as error:
            raise ValidationError({"file": list(error.messages)}) from None
        if len(sheet.rows) > MAX_ROWS:
            raise ValidationError(
                {"file": [_("Import at most %(max)d assets at a time.") % {"max": MAX_ROWS}]}
            )
        form: Any = request.data
        raw = form.get("columns")
        if raw:
            try:
                columns = json.loads(raw)
            except ValueError:
                raise ValidationError({"columns": [_("The mapping isn't readable.")]}) from None
        else:
            columns = as_columns(suggest(ASSET_IMPORT.key, sheet.headers))
        apply = str(form.get("apply", "")).lower() in ("1", "true", "yes")
        try:
            report = import_assets(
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
                    for f in ASSET_IMPORT.fields
                ],
                **report_json(report),
            }
        )
