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
- ``POST batches/<id>/decisions/build`` — run the mappers; ``GET`` / ``PATCH
  batches/<id>/decisions`` — review and answer the mapping decisions (T-01-T24);
- ``POST`` / ``GET batches/<id>/dry-run`` — the dry run and its report (T-01-T29);
  ``GET batches/<id>/dry-run/rows`` and ``…/dry-run/export?file_type=csv|xlsx|pdf`` — its rows
  and the same rows as a file (T-01-T30);
- ``POST batches/<id>/files`` (multipart, one or more ``file``) — upload (T-01-T08): stored with
  A-06, MIME by content, virus scan, SHA-256 dedupe within the batch ("already uploaded", 409).
  201 with the files; a refused file answers ``{code, detail}`` with its status (413, 415, 409,
  422, 503). Each file is read straight away (T-01-T09): its ``check`` holds the encoding, BOM,
  delimiter, sheet, header row, title rows skipped, headers, row count and the first 20 rows, or
  the ``error`` that made it unreadable;
- ``POST`` / ``GET batches/<id>/import`` — start (resume) the import job / where it is (T-01-T44);
- ``POST`` / ``GET batches/<id>/tieout`` and ``GET …/tieout/drill?code=&date=`` — the tie-out
  with Xero and one row's drill-down with its explanation (T-01-T45 / T46);
- ``POST`` / ``GET batches/<id>/exceptions`` and ``POST …/exceptions/fix`` — exceptions after the
  import and a draft correcting journal (T-01-T47);
- ``POST batches/<id>/undo`` (T-01-T48); ``GET`` / ``POST batches/<id>/finalise`` (T-01-T49);
- ``GET batches/<id>/audit`` and ``…/audit/export`` — the import audit report (T-01-T50).

Another organisation's batch is 404 (``tests/test_xero_import_isolation.py``: every batch route,
under either organisation's URL). The practice's migrations board (T-01-T52) is
``board_api`` (``/api/v1/practice/imports/xero/board``).

Feature key (T-01-T53): every endpoint is ``CORE`` — part of every organisation, never gated.
That is the plan's ``platform.migration`` rule ("in every package and the trial — never
gated"); a separate catalogue key would add nothing a package could switch off, and one left
out of a package would gate the acquisition funnel, so none is added.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import report
from .batches import start_batch
from .columns import confirm_columns, practice_for, suggest_columns
from .dates import FORMATS as DATE_FORMATS
from .decisions import decide
from .dialect import inspect
from .dryrun import run_dry_run
from .inspection import inspect_upload
from .models import Decision, DecisionKind, ExportType, ImportBatch, ImportFile, MappingDecision
from .permissions import DATA_IMPORT
from .review import build_decisions, bulk_decide, mark_mapped, one_by_one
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
        "as_at": file.as_at,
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
    as_at = serializers.DateField(required=False, allow_null=True)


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
        changed = [
            k for k in ("export_type", "date_format", "as_at") if k in payload.validated_data
        ]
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


# ---- mapping review (T-01-T24) ------------------------------------------------------------------

PAGE = 50
PAGE_MAX = 200


def decision_body(decision: MappingDecision) -> dict[str, Any]:
    return {
        "id": str(decision.public_id),
        "kind": decision.kind,
        "source_key": decision.source_key,
        "suggestion": decision.suggestion,
        "reason": decision.reason,
        "decision": decision.decision,
        "final": decision.final,
        "one_by_one": one_by_one(decision),
        "decided_by": decision.decided_by.email if decision.decided_by else None,
        "decided_at": decision.decided_at,
    }


def _int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(number, high))


class DecisionChangeSerializer(serializers.Serializer[Any]):
    action = serializers.ChoiceField(choices=["accepted", "changed", "skipped"])
    ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    kind = serializers.ChoiceField(choices=DecisionKind.choices, required=False)
    all_pending = serializers.BooleanField(required=False, default=False)
    final = serializers.DictField(required=False)


class BatchDecisionsView(APIView):
    """``GET decisions?kind=&decision=&q=&offset=&limit=`` — a page of decisions (offset paging
    with ``next_offset`` / ``prev_offset`` for ↑/↓ review) and the counts per decision;
    ``PATCH decisions`` ``{action, ids | kind + all_pending, final?}`` — accept / change / skip one
    or many (each audited); bulk accept leaves retypes, renumbers and the 820 split for one-by-one
    review (``left``)."""

    required_feature = FEATURE
    parser_classes = (JSONParser,)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_decisions",
        parameters=[
            OpenApiParameter("kind", str, enum=DecisionKind.values),
            OpenApiParameter("decision", str, enum=Decision.values),
            OpenApiParameter("q", str),
            OpenApiParameter("offset", int),
            OpenApiParameter("limit", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        batch = get_batch(public_id)
        rows = MappingDecision.objects.filter(batch=batch, deleted_at__isnull=True)
        kind = request.query_params.get("kind")
        if kind:
            rows = rows.filter(kind=kind)
        counts = {d: rows.filter(decision=d).count() for d in Decision.values}
        chosen = request.query_params.get("decision")
        if chosen:
            rows = rows.filter(decision=chosen)
        query = (request.query_params.get("q") or "").strip()
        if query:
            rows = rows.filter(Q(source_key__icontains=query) | Q(reason__icontains=query))
        total = rows.count()
        limit = _int(request.query_params.get("limit"), PAGE, 1, PAGE_MAX)
        offset = _int(request.query_params.get("offset"), 0, 0, max(total - 1, 0))
        page = list(rows.order_by("kind", "source_key")[offset : offset + limit])
        return Response(
            {
                "count": total,
                "counts": counts,
                "offset": offset,
                "limit": limit,
                "next_offset": offset + limit if offset + limit < total else None,
                "prev_offset": max(offset - limit, 0) if offset else None,
                "results": [decision_body(d) for d in page],
                "stats": batch.stats,
            }
        )

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_decisions_change",
        request=DecisionChangeSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        batch = get_batch(public_id)
        check_batch_open(batch)
        payload = DecisionChangeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        rows = MappingDecision.objects.filter(batch=batch, deleted_at__isnull=True)
        if data.get("ids"):
            rows = rows.filter(public_id__in=data["ids"])
        elif data.get("kind") and data.get("all_pending"):
            rows = rows.filter(kind=data["kind"], decision=Decision.PENDING)
        else:
            raise serializers.ValidationError(
                {"ids": [_("Choose the decisions, or a kind with all_pending.")]}
            )
        rows = rows.order_by("kind", "source_key")
        try:
            if data["action"] == Decision.CHANGED:
                single = list(rows[:2])
                if len(single) != 1:
                    raise serializers.ValidationError(
                        {"ids": [_("A change applies to one decision at a time.")]}
                    )
                done = [
                    decide(single[0], Decision.CHANGED, final=data.get("final"), user=request.user)
                ]
                left: list[MappingDecision] = []
            else:
                done, left = bulk_decide(rows, data["action"], user=request.user)
        except DjangoValidationError as error:
            return refused(error)
        mark_mapped(batch)
        return Response(
            {
                "updated": len(done),
                "results": [decision_body(d) for d in done],
                "left": [decision_body(d) for d in left],
            }
        )


class BatchDecisionsBuildView(APIView):
    """``POST decisions/build`` — run every mapper on the parsed rows (T-01-T15 … T23)."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_decisions_build",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        batch = get_batch(public_id)
        check_batch_open(batch)
        return Response(build_decisions(batch))


# ---- dry run (T-01-T29) -------------------------------------------------------------------------


class BatchDryRunView(APIView):
    """``POST dry-run`` — run every loader in a transaction that is rolled back and keep the
    report; ``GET dry-run`` — the last report (404 before the first)."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_dry_run_report", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        report = get_batch(public_id).stats.get("dry_run")
        if not report:
            raise NotFound
        return Response(report)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_dry_run", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        batch = get_batch(public_id)
        check_batch_open(batch)
        return Response(run_dry_run(batch, user=request.user))


class BatchImportView(APIView):
    """``POST import`` — start (or resume) the import job (T-01-T44): 202 with the job; refused
    (409) without a clean dry run. ``GET import`` — where it is (``stats.import``; 404 before)."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_import_state", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        batch = get_batch(public_id)
        state = batch.stats.get("import")
        if not state:
            raise NotFound
        return Response({"status": batch.status, **state})

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_import", request=None, responses={202: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .importer import ImportRefused
        from .tasks import start_import

        batch = get_batch(public_id)
        try:
            run = start_import(batch, user=request.user)
        except ImportRefused as refused:
            return Response(
                {"code": refused.code, "detail": refused.message}, status=status.HTTP_409_CONFLICT
            )
        return Response({"job": str(run.public_id)}, status=status.HTTP_202_ACCEPTED)


class BatchTieoutView(APIView):
    """``POST tieout`` — compare Xero's trial balances with Numo9's (T-01-T45) and keep the
    result; ``GET tieout`` — the last one (404 before the first)."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_tieout_report", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        result = get_batch(public_id).stats.get("tieout")
        if not result:
            raise NotFound
        return Response(result)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_tieout", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .tieout import tieout

        return Response(tieout(get_batch(public_id)))


class BatchTieoutDrillView(APIView):
    """``GET tieout/drill?code=&date=`` — one row of one date (T-01-T46): Xero's trial balance
    rows, Numo9's lines of the period and the explanation of the difference."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_tieout_drill",
        parameters=[
            OpenApiParameter("code", str, required=True),
            OpenApiParameter("date", str, required=True),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        import datetime as dt

        from .tieout import drill

        batch = get_batch(public_id)
        code = (request.query_params.get("code") or "").strip()
        try:
            day = dt.date.fromisoformat(request.query_params.get("date") or "")
        except ValueError:
            day = None
        if not code or day is None:
            return Response(
                {
                    "code": "xero_import.tieout.drill_params",
                    "detail": _("Give the account code and the date (YYYY-MM-DD)."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(drill(batch, code, day))


class BatchExceptionsView(APIView):
    """``POST exceptions`` — run the exceptions engine for the organisation and the importer's
    own checks (T-01-T47); ``GET exceptions`` — the last list (404 before the first)."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(operation_id="xero_import_exceptions_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        found = get_batch(public_id).stats.get("exceptions")
        if not found:
            raise NotFound
        return Response(found)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_exceptions", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .exceptions import check_import

        batch = get_batch(public_id)
        check_import(batch, user=request.user)
        return Response(batch.stats["exceptions"])


class FixSerializer(serializers.Serializer[Any]):
    key = serializers.CharField(max_length=200)


class BatchExceptionFixView(APIView):
    """``POST exceptions/fix`` ``{key}`` — the exception's correcting journal as a **draft**
    (never posted here); 201 with the draft journal."""

    required_feature = FEATURE
    parser_classes = (JSONParser,)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_exception_fix",
        request=FixSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .exceptions import draft_fix

        batch = get_batch(public_id)
        payload = FixSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            entry = draft_fix(batch, payload.validated_data["key"], user=request.user)
        except DjangoValidationError as refused:
            return Response(
                {
                    "code": getattr(refused, "code", None) or "xero_import.fix.refused",
                    "detail": " ".join(refused.messages),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {"journal": str(entry.public_id), "status": entry.status},
            status=status.HTTP_201_CREATED,
        )


class UndoSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)


class BatchUndoView(APIView):
    """``POST undo`` ``{reason}`` — undo the import before it is finalised (T-01-T48): 200 with
    what was done; 409 once finalised."""

    required_feature = FEATURE
    parser_classes = (JSONParser,)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_undo",
        request=UndoSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .undo import UndoRefused, undo_batch

        batch = get_batch(public_id)
        payload = UndoSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            summary = undo_batch(
                batch, user=request.user, reason=payload.validated_data.get("reason", "")
            )
        except UndoRefused as refused:
            return Response(
                {"code": refused.code, "detail": " ".join(refused.messages)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(summary)


class FinaliseSerializer(serializers.Serializer[Any]):
    confirm = serializers.CharField(max_length=300, required=False, allow_blank=True)


class BatchFinaliseView(APIView):
    """``GET finalise`` — the checklist (T-01-T49); ``POST finalise`` ``{confirm}`` (the
    organisation's name typed) — finalise: 200 with the locks set / 409 with the first failed
    check's code and every reason."""

    required_feature = FEATURE
    parser_classes = (JSONParser,)

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_finalise_checklist", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .finalise import readiness

        batch = get_batch(public_id)
        items = readiness(batch)
        return Response(
            {
                "status": batch.status,
                "organisation": batch.organisation.name,
                "items": items,
                "ready": all(i["ok"] for i in items),
                "finalise": batch.stats.get("finalise"),
            }
        )

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_finalise",
        request=FinaliseSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .finalise import FinaliseRefused, finalise

        batch = get_batch(public_id)
        payload = FinaliseSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            result = finalise(
                batch, user=request.user, confirm=payload.validated_data.get("confirm", "")
            )
        except FinaliseRefused as refused:
            return Response(
                {"code": refused.code, "detail": " ".join(refused.messages)},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(result)


class BatchAuditView(APIView):
    """``GET audit?action=&record_type=&offset=&limit=`` — the import audit report (T-01-T50):
    every record the batch created or changed with its source file / row and before → after."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_audit_report",
        parameters=[
            OpenApiParameter("action", str, enum=["created", "updated", "other"]),
            OpenApiParameter("record_type", str),
            OpenApiParameter("offset", int),
            OpenApiParameter("limit", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .audit_report import audit_rows

        batch = get_batch(public_id)
        rows = audit_rows(
            batch,
            action=request.query_params.get("action", ""),
            record_type=request.query_params.get("record_type", ""),
        )
        offset = max(0, int(request.query_params.get("offset") or 0))
        limit = min(PAGE_MAX * 10, max(1, int(request.query_params.get("limit") or PAGE)))
        return Response(
            {"count": len(rows), "results": [r.as_dict() for r in rows[offset : offset + limit]]}
        )


class BatchAuditExportView(APIView):
    """``GET audit/export?file_type=csv|xlsx|pdf&action=&record_type=`` — the screen's rows."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_audit_export",
        parameters=[
            OpenApiParameter("file_type", str, enum=["csv", "xlsx", "pdf"]),
            OpenApiParameter("action", str),
            OpenApiParameter("record_type", str),
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        from .audit_report import export

        batch = get_batch(public_id)
        file_type = request.query_params.get("file_type", "csv")
        if file_type not in ("csv", "xlsx", "pdf"):
            raise serializers.ValidationError({"file_type": [_("Choose CSV, XLSX or PDF.")]})
        content, mime, name = export(
            batch,
            file_type,
            action=request.query_params.get("action", ""),
            record_type=request.query_params.get("record_type", ""),
        )
        response = HttpResponse(content, content_type=mime)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class BatchDryRunRowsView(APIView):
    """``GET dry-run/rows?export_type=&action=&offset=&limit=`` — the report's rows (T-01-T30)."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_dry_run_rows",
        parameters=[
            OpenApiParameter("export_type", str),
            OpenApiParameter("action", str, enum=["create", "update", "skip", "reject"]),
            OpenApiParameter("offset", int),
            OpenApiParameter("limit", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        batch = get_batch(public_id)
        rows, total = report.page(
            batch,
            export_type=request.query_params.get("export_type", ""),
            action=request.query_params.get("action", ""),
            offset=_int(request.query_params.get("offset"), 0, 0, 10_000_000),
            limit=_int(request.query_params.get("limit"), 200, 1, 1000),
        )
        return Response({"count": total, "results": [r.as_dict() for r in rows]})


class BatchDryRunExportView(APIView):
    """``GET dry-run/export?file_type=csv|xlsx|pdf&export_type=&action=`` — the rows on screen
    (the same filters) as a file (T-01-T30)."""

    required_feature = FEATURE

    @requires_permission(DATA_IMPORT.key)
    @extend_schema(
        operation_id="xero_import_dry_run_export",
        parameters=[
            OpenApiParameter("file_type", str, enum=["csv", "xlsx", "pdf"]),
            OpenApiParameter("export_type", str),
            OpenApiParameter("action", str),
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        batch = get_batch(public_id)
        file_type = request.query_params.get("file_type", "csv")
        if file_type not in ("csv", "xlsx", "pdf"):
            raise serializers.ValidationError({"file_type": [_("Choose CSV, XLSX or PDF.")]})
        content, mime, name = report.export(
            batch,
            file_type,
            export_type=request.query_params.get("export_type", ""),
            action=request.query_params.get("action", ""),
        )
        response = HttpResponse(content, content_type=mime)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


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
