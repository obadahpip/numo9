"""Xero importer API, under ``/api/v1/o/<org>/imports/xero/``. Permission ``data.import``
(A-03); part of every package and the trial — never gated (the plan's ``platform.migration``:
declared ``CORE``, U-01).

- ``GET batches`` — the organisation's batches, newest first · ``POST batches``
  ``{conversion_date}`` — start one (201; a second active batch → 400 ``xero_import.batch.exists``);
- ``GET batches/<id>`` — the batch with its files; ``GET`` / ``PATCH batches/<id>/files/<file>``
  ``{export_type?, date_format?}`` — correct the detected type or date format (T-01-T10 / T11);
- ``GET`` / ``PUT batches/<id>/files/<file>/columns`` — suggested column mapping and its
  confirmation, saved as a practice profile on request (T-01-T12);
- ``POST batches/<id>/files/<file>/parse`` — read the rows in the background (T-01-T14);
- ``POST batches/<id>/files`` (multipart, one or more ``file``) — upload (T-01-T08): stored with
  A-06, MIME by content, virus scan, SHA-256 dedupe within the batch ("already uploaded", 409).
  201 with the files; a refused file answers ``{code, detail}`` with its status (413, 415, 409,
  422, 503). Each file is read straight away (T-01-T09): its ``check`` holds the encoding, BOM,
  delimiter, sheet, header row, title rows skipped, headers, row count and the first 20 rows, or
  the ``error`` that made it unreadable.

Another organisation's batch is 404.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .batches import start_batch
from .columns import confirm_columns, practice_for, suggest_columns
from .dates import FORMATS as DATE_FORMATS
from .dialect import inspect
from .inspection import inspect_upload
from .models import ExportType, ImportBatch, ImportFile
from .permissions import DATA_IMPORT
from .signatures import BY_TYPE, sheet_score
from .tasks import start_parse
from .uploads import add_file, check_batch_open, read_bytes

#: The plan's feature key ``platform.migration`` is in every package and the trial (never
#: gated — migration is the acquisition funnel): the endpoints are part of every organisation.
FEATURE = CORE


# ---- shapes -------------------------------------------------------------------------------------


def file_body(file: ImportFile) -> dict[str, Any]:
    return {
        "id": str(file.public_id),
        "name": file.name,
        "size": file.size,
        "mime": file.mime,
        "sha256": file.sha256,
        "export_type": file.export_type,
        "encoding": file.encoding,
        "delimiter": file.delimiter,
        "sheet": file.sheet,
        "header_row": file.header_row,
        "date_format": file.date_format,
        "row_count": file.row_count,
        "columns": file.columns,
        "status": file.status,
        "row_stats": file.row_stats,
        "created_at": file.created_at,
    }


def batch_body(batch: ImportBatch, *, files: bool = True) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": str(batch.public_id),
        "source": batch.source,
        "kind": batch.kind,
        "conversion_date": batch.conversion_date,
        "status": batch.status,
        "stats": batch.stats,
        "created_at": batch.created_at,
        "created_by": batch.created_by.email if batch.created_by else None,
    }
    if files:
        body["files"] = [
            file_body(f) for f in batch.files.filter(deleted_at__isnull=True).order_by("created_at")
        ]
    return body


def get_batch(public_id: Any) -> ImportBatch:
    found: ImportBatch | None = ImportBatch.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


def refused(error: DjangoValidationError) -> Response:
    """``{code, detail, errors: [{field, code, message}]}`` — the first problem's code first."""
    problems: list[dict[str, str]] = []
    if hasattr(error, "error_dict"):
        for name, items in error.error_dict.items():
            problems += [
                {"field": name, "code": e.code or "invalid", "message": " ".join(e.messages)}
                for e in items
            ]
    body: dict[str, Any] = {
        "code": (problems[0]["code"] if problems else None)
        or getattr(error, "code", None)
        or "invalid",
        "detail": " ".join(str(m) for m in error.messages),
    }
    if problems:
        body["errors"] = problems
    if getattr(error, "params", None):
        body["params"] = error.params
    return Response(body, status=status.HTTP_400_BAD_REQUEST)


# ---- batches ------------------------------------------------------------------------------------


class StartSerializer(serializers.Serializer[Any]):
    conversion_date = serializers.DateField()


class BatchListView(APIView):
    required_feature = FEATURE
    parser_classes = (JSONParser,)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_batches", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        batches = ImportBatch.objects.filter(deleted_at__isnull=True).order_by("-created_at")
        return Response({"results": [batch_body(b, files=False) for b in batches]})

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_batch_start",
        request=StartSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        payload = StartSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            batch = start_batch(
                current_org(), payload.validated_data["conversion_date"], user=request.user
            )
        except DjangoValidationError as error:
            return refused(error)
        return Response(batch_body(batch), status=status.HTTP_201_CREATED)


class BatchDetailView(APIView):
    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_batch", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(batch_body(get_batch(public_id)))


# ---- files (T-01-T08) ---------------------------------------------------------------------------


class UploadSerializer(serializers.Serializer[Any]):
    file = serializers.FileField()


class FileChangeSerializer(serializers.Serializer[Any]):
    export_type = serializers.ChoiceField(choices=ExportType.choices, required=False)
    date_format = serializers.ChoiceField(choices=DATE_FORMATS, required=False)


def get_file(batch: ImportBatch, public_id: Any) -> ImportFile:
    found: ImportFile | None = ImportFile.objects.filter(
        batch=batch, public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


class BatchFileView(APIView):
    """``GET`` / ``PATCH batches/<id>/files/<file>`` — the file; the person may correct the
    detected export type and date format (T-01-T10 / T11), audited."""

    required_feature = FEATURE
    parser_classes = (JSONParser,)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_file", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any, file_id: Any) -> Response:
        return Response(file_body(get_file(get_batch(public_id), file_id)))

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_file_change",
        request=FileChangeSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any, file_id: Any) -> Response:
        batch = get_batch(public_id)
        check_batch_open(batch)
        file = get_file(batch, file_id)
        payload = FileChangeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        changed = [k for k in ("export_type", "date_format") if k in payload.validated_data]
        for key in changed:
            setattr(file, key, payload.validated_data[key])
        if changed:
            file.save(update_fields=[*changed, "updated_at"])
        return Response(file_body(file))


# ---- column mapping (T-01-T12) ------------------------------------------------------------------


class ColumnsSerializer(serializers.Serializer[Any]):
    columns = serializers.DictField(child=serializers.CharField(allow_blank=True))
    export_type = serializers.ChoiceField(choices=ExportType.choices, required=False)
    save_as = serializers.CharField(required=False, allow_blank=True, max_length=80)


def _file_records(file: ImportFile) -> tuple[list[str], list[dict[str, str]]]:
    found = inspect(read_bytes(file), file.name, sheet=file.sheet or None, score_sheet=sheet_score)
    return list(found.headers), [cells for _n, cells in found.records()[:20]]


class FileColumnsView(APIView):
    """``GET files/<file>/columns`` — one suggestion per header (profile, saved, exact, similar,
    none) with sample values, the fields of the export type and the profile applied;
    ``PUT files/<file>/columns`` ``{columns, export_type?, save_as?}`` — confirm (and save as the
    practice's profile, or the organisation's saved mapping)."""

    required_feature = FEATURE
    parser_classes = (JSONParser,)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_columns", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any, file_id: Any) -> Response:
        file = get_file(get_batch(public_id), file_id)
        headers, rows = _file_records(file)
        wanted = request.query_params.get("export_type") or file.export_type
        practice = practice_for(current_org(), request.user)
        kind, suggestions, profile = suggest_columns(wanted, headers, rows, practice=practice)
        fields = (
            [
                {"key": f.key, "label": str(f.label), "required": f.required}
                for f in BY_TYPE[kind].fields
            ]
            if kind in BY_TYPE
            else []
        )
        return Response(
            {
                "file": file_body(file),
                "export_type": kind,
                "profile": profile,
                "columns": [s.as_dict() for s in suggestions],
                "fields": fields,
                "export_types": [
                    {"key": k, "label": str(v)} for k, v in ExportType.choices if k in BY_TYPE
                ],
            }
        )

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_columns_confirm",
        request=ColumnsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any, file_id: Any) -> Response:
        batch = get_batch(public_id)
        check_batch_open(batch)
        file = get_file(batch, file_id)
        payload = ColumnsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        try:
            confirm_columns(
                file,
                data["columns"],
                export_type=data.get("export_type"),
                save_as=data.get("save_as", ""),
                practice=practice_for(current_org(), request.user),
                user=request.user,
            )
        except DjangoValidationError as error:
            return refused(error)
        return Response(file_body(file))


# ---- reading rows (T-01-T14) --------------------------------------------------------------------


class FileParseView(APIView):
    """``POST batches/<id>/files/<file>/parse`` — read the file's rows in the background (A-08
    job; the same file and mapping twice runs once). 202 with the job."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_parse", request=None, responses={202: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any, file_id: Any) -> Response:
        batch = get_batch(public_id)
        check_batch_open(batch)
        file = get_file(batch, file_id)
        if file.export_type not in BY_TYPE or not file.columns:
            return Response(
                {
                    "code": "xero_import.file.not_mapped",
                    "detail": _("Choose the file's type and confirm its columns first."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        run = start_parse(file, user=request.user)
        return Response(
            {"file": file_body(file), "job": str(run.public_id)}, status=status.HTTP_202_ACCEPTED
        )


class BatchFilesView(APIView):
    required_feature = FEATURE
    parser_classes = (MultiPartParser, FormParser)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_upload",
        request={"multipart/form-data": UploadSerializer},
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        batch = get_batch(public_id)
        uploads = request.FILES.getlist("file")
        if not uploads:
            raise serializers.ValidationError({"file": [_("Choose a file to upload.")]})
        bodies = []
        for upload in uploads:
            data = upload.read()
            file = add_file(batch, upload.name or "", data, user=request.user)
            check = inspect_upload(file, data)  # T-01-T09: encoding, dialect, sheet, preview
            bodies.append({**file_body(file), "check": check})
        return Response({"files": bodies}, status=status.HTTP_201_CREATED)
