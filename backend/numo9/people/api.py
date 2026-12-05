"""Workers API (M-01-T10), under ``/api/v1/o/<org>/people/``.

- ``workers`` — ``GET`` the workers (filters ``q`` — name, preferred name or employee number
  contains; ``status`` — one or more, comma-separated; ``type``; ``province`` — province of
  employment today; ``archived=true`` for archived ones; ``ordering`` ``name`` (default),
  ``-name``, ``number``, ``hire_date``, ``-hire_date``; pages of ``limit`` 1–1,000 (200) from
  ``offset``), with counts by type for the list's tabs; ``POST`` a worker (Draft unless
  ``status`` says otherwise; ``sin`` / ``bank`` accepted, validated, never returned);
- ``workers/import`` — ``POST`` (multipart ``file``, ``columns`` JSON mapping or the suggested
  one, ``apply``): dry run by default — the rows' actions, changes (SIN as ``{"masked": true}``)
  and errors per column (M-01-T15, ``numo9.people.importing``);
- ``workers/<id>`` — ``GET`` the profile: every field, masked SIN / bank (``*** *** 286``),
  province-of-employment history, employment periods, the status actions allowed now; ``PATCH``
  any field (``province_of_employment`` with ``province_effective_from`` records a move, M-01-T04);
  ``DELETE`` archives (soft delete: posted pay runs keep pointing at it);
- ``workers/<id>/status`` — ``POST`` ``{action: activate | start_leave | end_leave | terminate |
  rehire, day, reason}`` (M-01-T06, 400 ``people.status.transition`` for an illegal move);
- ``workers/export`` — ``GET`` CSV / XLSX of the filtered list's columns (never SIN or bank;
  M-01-T11, ``numo9.people.export``);
- ``workers/<id>/reveal-sin`` / ``reveal-bank`` — ``numo9.people.reveal_api`` (M-01-T09).

No response but a reveal ever contains the SIN or bank numbers (``tests/test_people_api.py``
checks every route's output). Feature keys ``payroll.hr_core.read`` / ``.write`` (402 naming
Payroll when the package lacks it); permissions ``hr.worker.view`` / ``.edit``; another
organisation's worker is a 404. ``department`` (M-02-T08) filters on the department of the
worker's primary position today.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import Locale
from numo9.assets.import_api import report_json
from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.contacts.models import Contact
from numo9.imports.mapping import as_columns, suggest
from numo9.imports.parser import parse_file
from numo9.orgsettings.validators import Province
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import export, lifecycle, pii, provinces
from .importing import WORKER_IMPORT, import_workers
from .models import PayMethod, Worker, WorkerStatus, WorkerType
from .permissions import WORKER_EDIT, WORKER_VIEW
from .reveal_api import live_worker

READ = "payroll.hr_core.read"
WRITE = "payroll.hr_core.write"
DEFAULT_LIMIT, MAX_LIMIT = 200, 1000
MAX_IMPORT_ROWS = 10_000
#: The encrypted columns: never loaded for lists (masks come from sin_last3).
ENCRYPTED = ("sin", "bank_institution", "bank_transit", "bank_account")
PLAIN_FIELDS = (
    "external_id",
    "type",
    "employee_number",
    "legal_first_name",
    "legal_last_name",
    "preferred_name",
    "date_of_birth",
    "language",
    "email",
    "phone",
    "address_line1",
    "address_line2",
    "city",
    "province",
    "postal_code",
    "province_of_employment",
    "hire_date",
    "termination_date",
    "status",
    "pay_method",
    "sin_expiry",
)
ORDERING = {
    "name": ("legal_last_name", "legal_first_name", "id"),
    "-name": ("-legal_last_name", "-legal_first_name", "-id"),
    "number": ("employee_number", "id"),
    "hire_date": ("hire_date", "id"),
    "-hire_date": ("-hire_date", "-id"),
}


# ---- output --------------------------------------------------------------------------------------


def _url(worker: Worker) -> str:
    return f"/o/{worker.organisation.public_id}/people/employees/{worker.public_id}"


def summary(worker: Worker) -> dict[str, Any]:
    """A list row: no decryption (the SIN mask comes from the cached digits)."""
    return {
        "id": str(worker.public_id),
        "employee_number": worker.employee_number,
        "display_name": worker.display_name,
        "legal_first_name": worker.legal_first_name,
        "legal_last_name": worker.legal_last_name,
        "preferred_name": worker.preferred_name,
        "type": worker.type,
        "status": worker.status,
        "province_of_employment": worker.province_of_employment,
        "email": worker.email,
        "hire_date": worker.hire_date,
        "termination_date": worker.termination_date,
        "pay_method": worker.pay_method,
        "sin": {"masked": pii.sin_masked(worker), "has_value": pii.has_sin(worker)},
        "url": _url(worker),
    }


def detail(worker: Worker) -> dict[str, Any]:
    body = {
        "id": str(worker.public_id),
        **{name: getattr(worker, name) for name in PLAIN_FIELDS},
        "display_name": worker.display_name,
        "is_quebec": worker.is_quebec,
        "contact": (
            {"id": str(worker.contact.public_id), "name": worker.contact.display_name}
            if worker.contact_id and worker.contact
            else None
        ),
        "sin": {
            "masked": pii.sin_masked(worker),
            "has_value": pii.has_sin(worker),
            "temporary": worker.sin_last3 != "" and worker.sin_expiry is not None,
        },
        "bank": {"masked": pii.bank_masked(worker), "has_value": pii.has_bank(worker)},
        "province_history": [
            {
                "province": row.province,
                "effective_from": row.effective_from,
                "effective_to": row.effective_to,
            }
            for row in provinces.history(worker)
        ],
        "employment_periods": [
            {
                "start_date": p.start_date,
                "end_date": p.end_date,
                "termination_reason": p.termination_reason,
            }
            for p in lifecycle.periods(worker)
        ],
        "allowed_actions": _actions(worker),
        "created_at": worker.created_at,
        "updated_at": worker.updated_at,
        "archived": worker.deleted_at is not None,
        "url": _url(worker),
    }
    return body


def _actions(worker: Worker) -> list[str]:
    return {
        WorkerStatus.DRAFT: ["activate"],
        WorkerStatus.ACTIVE: ["start_leave", "terminate"],
        WorkerStatus.ON_LEAVE: ["end_leave", "terminate"],
        WorkerStatus.TERMINATED: ["rehire"],
    }.get(WorkerStatus(worker.status), [])


# ---- input ---------------------------------------------------------------------------------------


class BankInput(serializers.Serializer[Any]):
    institution = serializers.CharField(max_length=10, allow_blank=True)
    transit = serializers.CharField(max_length=10, allow_blank=True)
    account = serializers.CharField(max_length=20, allow_blank=True)


class WorkerInput(serializers.Serializer[Any]):
    type = serializers.ChoiceField(WorkerType.choices, required=False)
    external_id = serializers.CharField(max_length=100, allow_blank=True, required=False)
    employee_number = serializers.CharField(max_length=20, allow_blank=True, required=False)
    legal_first_name = serializers.CharField(max_length=100, required=False)
    legal_last_name = serializers.CharField(max_length=100, required=False)
    preferred_name = serializers.CharField(max_length=100, allow_blank=True, required=False)
    date_of_birth = serializers.DateField(allow_null=True, required=False)
    language = serializers.ChoiceField(Locale.choices, required=False)
    email = serializers.EmailField(allow_blank=True, required=False)
    phone = serializers.CharField(max_length=30, allow_blank=True, required=False)
    address_line1 = serializers.CharField(max_length=200, allow_blank=True, required=False)
    address_line2 = serializers.CharField(max_length=200, allow_blank=True, required=False)
    city = serializers.CharField(max_length=100, allow_blank=True, required=False)
    province = serializers.ChoiceField(Province.choices, allow_blank=True, required=False)
    postal_code = serializers.CharField(max_length=10, allow_blank=True, required=False)
    province_of_employment = serializers.ChoiceField(Province.choices, required=False)
    province_effective_from = serializers.DateField(required=False)
    hire_date = serializers.DateField(required=False)
    termination_date = serializers.DateField(allow_null=True, required=False)
    status = serializers.ChoiceField(WorkerStatus.choices, required=False)
    pay_method = serializers.ChoiceField(PayMethod.choices, required=False)
    contact = serializers.UUIDField(allow_null=True, required=False)
    sin = serializers.CharField(max_length=20, allow_blank=True, required=False, write_only=True)
    sin_expiry = serializers.DateField(allow_null=True, required=False)
    bank = BankInput(required=False, allow_null=True, write_only=True)


class StatusInput(serializers.Serializer[Any]):
    action = serializers.ChoiceField(sorted(lifecycle.ACTIONS))
    day = serializers.DateField(required=False)
    reason = serializers.CharField(max_length=200, allow_blank=True, required=False)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _contact(public_id: Any) -> Contact | None:
    if public_id is None:
        return None
    found: Contact | None = Contact.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise drf_errors(
            DjangoValidationError(
                {"contact": DjangoValidationError("There's no such contact.", code="invalid")}
            )
        )
    return found


def apply(worker: Worker, data: dict[str, Any]) -> None:
    """Copy validated input onto the worker (sensitive values through pii)."""
    for name in PLAIN_FIELDS:
        if name in data and name not in ("province_of_employment", "status"):
            value = data[name]
            setattr(worker, name, "" if value is None and name not in _NULLABLE else value)
    if "contact" in data:
        worker.contact = _contact(data["contact"])
    if "sin" in data:
        pii.set_sin(worker, data["sin"])
    if "bank" in data:
        bank = data["bank"] or {}
        pii.set_bank(
            worker, bank.get("institution", ""), bank.get("transit", ""), bank.get("account", "")
        )
        if pii.has_bank(worker) and "pay_method" not in data:
            worker.pay_method = PayMethod.DIRECT_DEPOSIT


_NULLABLE = frozenset({"date_of_birth", "termination_date", "sin_expiry"})


# ---- views ---------------------------------------------------------------------------------------

LIST_PARAMETERS = [
    OpenApiParameter("q", OpenApiTypes.STR, description="Name or employee number contains"),
    OpenApiParameter("status", OpenApiTypes.STR, description="draft,active,on_leave,terminated"),
    OpenApiParameter("type", OpenApiTypes.STR, description="employee or contractor"),
    OpenApiParameter("province", OpenApiTypes.STR, description="Province of employment"),
    OpenApiParameter("department", OpenApiTypes.UUID, description="Primary department today"),
    OpenApiParameter("archived", OpenApiTypes.BOOL),
    OpenApiParameter("ordering", OpenApiTypes.STR, description="name, -name, number, hire_date"),
    OpenApiParameter("limit", OpenApiTypes.INT),
    OpenApiParameter("offset", OpenApiTypes.INT),
]


def _int(params: Any, name: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(params.get(name, default))))
    except (TypeError, ValueError):
        return default


def filtered(params: Any) -> QuerySet[Worker]:
    """The workers matching the list filters (also used by the export, M-01-T11)."""
    archived = str(params.get("archived", "")).lower() in ("1", "true", "yes")
    rows = Worker.objects.filter(deleted_at__isnull=not archived)
    if q := str(params.get("q", "")).strip():
        rows = rows.filter(
            Q(legal_first_name__icontains=q)
            | Q(legal_last_name__icontains=q)
            | Q(preferred_name__icontains=q)
            | Q(employee_number__icontains=q)
        )
    if statuses := [s for s in str(params.get("status", "")).split(",") if s]:
        rows = rows.filter(status__in=statuses)
    if kind := params.get("type"):
        rows = rows.filter(type=kind)
    if province := params.get("province"):
        rows = rows.filter(province_of_employment=str(province).upper())
    if department := params.get("department"):
        # M-02-T08: the department of the worker's primary position today.
        today = timezone.localdate()
        rows = rows.filter(
            Q(assignments__effective_to__isnull=True) | Q(assignments__effective_to__gte=today),
            assignments__position__department__public_id=department,
            assignments__is_primary=True,
            assignments__deleted_at__isnull=True,
            assignments__effective_from__lte=today,
        ).distinct()
    return rows


class WorkerListView(APIView):
    queryset = Worker._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_workers_list",
        parameters=LIST_PARAMETERS,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        rows = filtered(params)
        counts = {
            row["type"]: row["n"]
            for row in Worker.objects.filter(deleted_at__isnull=True)
            .values("type")
            .annotate(n=Count("id"))
        }
        order = ORDERING.get(str(params.get("ordering", "name")), ORDERING["name"])
        count = rows.count()
        limit = _int(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT)
        offset = _int(params, "offset", 0, 0, 10**9)
        page = list(
            rows.select_related("organisation")
            .defer(*ENCRYPTED)
            .order_by(*order)[offset : offset + limit]
        )
        return Response(
            {
                "count": count,
                "results": [summary(w) for w in page],
                "next_offset": offset + limit if offset + limit < count else None,
                "counts": {
                    "employee": counts.get(WorkerType.EMPLOYEE, 0),
                    "contractor": counts.get(WorkerType.CONTRACTOR, 0),
                },
            }
        )

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_workers_create",
        request=WorkerInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(WorkerInput, request.data)
        worker = Worker(
            organisation=current_org(),
            created_by=request.user if request.user.is_authenticated else None,
            province_of_employment=data.get("province_of_employment", ""),
            status=data.get("status", WorkerStatus.DRAFT),
        )
        apply(worker, data)
        try:
            with transaction.atomic():
                worker.full_clean()
                worker.save()
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(detail(worker), status=status.HTTP_201_CREATED)


class WorkerExportView(APIView):
    """``GET workers/export?file_type=csv|xlsx&columns=…`` + the list filters (M-01-T11)."""

    queryset = Worker._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_workers_export",
        parameters=[
            *LIST_PARAMETERS,
            OpenApiParameter("file_type", OpenApiTypes.STR, description="csv (default) or xlsx"),
            OpenApiParameter("columns", OpenApiTypes.STR, description="Column ids, in order"),
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> HttpResponse:
        params = request.query_params
        order = ORDERING.get(str(params.get("ordering", "name")), ORDERING["name"])
        rows = filtered(params).defer(*ENCRYPTED).order_by(*order)
        columns = export.chosen(params.get("columns"))
        headers, values = export.table(rows.iterator(chunk_size=500), columns)
        stamp = timezone.localdate().isoformat()
        if params.get("file_type") == "xlsx":
            response = HttpResponse(
                export.as_xlsx(headers, values),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            name = f"workers-{stamp}.xlsx"
        else:
            response = HttpResponse(
                export.as_csv(headers, values), content_type="text/csv; charset=utf-8"
            )
            name = f"workers-{stamp}.csv"
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class WorkerImportView(APIView):
    """``POST workers/import`` (multipart ``file``, ``columns`` JSON, ``apply``) — M-01-T15."""

    queryset = Worker._base_manager.none()
    parser_classes = [MultiPartParser]

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_workers_import",
        summary="Import workers from CSV / XLSX: dry run (default) or apply",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": [_("Choose a CSV or Excel file.")]})
        try:
            sheet = parse_file(upload.read(), upload.name or "workers.csv").sheet
        except DjangoValidationError as error:
            raise ValidationError({"file": list(error.messages)}) from None
        if len(sheet.rows) > MAX_IMPORT_ROWS:
            raise ValidationError(
                {
                    "file": [
                        _("Import at most %(max)d workers at a time.") % {"max": MAX_IMPORT_ROWS}
                    ]
                }
            )
        form: Any = request.data
        raw = form.get("columns")
        if raw:
            try:
                columns = json.loads(raw)
            except ValueError:
                raise ValidationError({"columns": [_("The mapping isn't readable.")]}) from None
        else:
            columns = as_columns(suggest(WORKER_IMPORT.key, sheet.headers))
        apply_it = str(form.get("apply", "")).lower() in ("1", "true", "yes")
        try:
            report = import_workers(
                sheet, columns, apply=apply_it, actor=request.user, filename=upload.name or ""
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(
            {
                "headers": list(sheet.headers),
                "columns": columns,
                "fields": [
                    {
                        "key": f.key,
                        "label": str(f.label),
                        "match_key": f.match_key,
                        "required": f.required,
                    }
                    for f in WORKER_IMPORT.fields
                ],
                **report_json(report),
            }
        )


class WorkerDetailView(APIView):
    queryset = Worker._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_worker_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(detail(live_worker(public_id)))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_worker_update",
        request=WorkerInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        worker = live_worker(public_id)
        data = _valid(WorkerInput, request.data)
        if "status" in data and data["status"] != worker.status:
            raise drf_errors(
                DjangoValidationError(
                    {
                        "status": DjangoValidationError(
                            _("Change the status with an action (activate, terminate…)."),
                            code="people.status.use_action",
                        )
                    }
                )
            )
        try:
            with transaction.atomic():
                apply(worker, data)
                worker.full_clean()
                worker.save()
                moved = data.get("province_of_employment")
                if moved and (
                    moved != worker.province_of_employment or "province_effective_from" in data
                ):
                    provinces.change_province(
                        worker,
                        moved,
                        data.get("province_effective_from") or timezone.localdate(),
                    )
                    worker.refresh_from_db()
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(detail(worker))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="people_worker_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        live_worker(public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkerStatusView(APIView):
    queryset = Worker._base_manager.none()

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_worker_status",
        request=StatusInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        worker = live_worker(public_id)
        data = _valid(StatusInput, request.data)
        arguments: dict[str, Any] = {}
        if data["action"] in ("terminate", "rehire"):
            arguments["day"] = data.get("day") or timezone.localdate()
        if data["action"] == "terminate":
            arguments["reason"] = data.get("reason", "")
        try:
            lifecycle.transition(worker, data["action"], **arguments)
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        worker.refresh_from_db()
        return Response(detail(worker))
