"""EFT endpoints (N-06-T09), under ``/api/v1/o/<org>/``.

Direct-deposit file of a pay run (wizard step 5):

- ``GET payroll/runs/<id>/eft-file`` — what the file holds or would hold: count, total, due date,
  who is left out and why, what blocks it, the payroll originators to choose from (masked), the
  next file creation number, the current file (name, number, checksum, downloads). No bank
  number. Permission ``payroll.runs.view``; feature ``payroll.core.read``.
- ``POST payroll/runs/<id>/eft-file`` ``{"originator": id, "regenerate": false, "reason": ""}`` —
  create the file (``numo9.eft.payroll.generate``): 201 with the summary and ``created: true``;
  200 ``created: false`` when the run already has one (same file back); 409 ``eft.payroll.*`` /
  ``eft.file.*`` with ``detail`` and the ``problems`` (employees to fix, values that don't fit).
  Permission ``payroll.eft.generate``; feature ``payroll.core.write``.
- ``GET payroll/runs/<id>/eft-file/download`` — the current file as an attachment
  (``text/plain``, ``X-Content-SHA256``), counted and audited; 409 ``eft.payroll.no_file``
  before a file exists.
  Permission ``payroll.eft.generate``; feature ``payroll.core.read``.

EFT originators (settings):

- ``GET eft/originators`` (``?purpose=payroll``) — masked list. Permission
  ``payroll.eft.generate``; feature ``payroll.core.read``.
- ``POST eft/originators`` — create; ``GET / PATCH / DELETE eft/originators/<id>`` — read, change,
  archive. 400 ``{field: [message]}`` with ``eft.originator.<field>`` codes. Permission
  ``payroll.eft.settings`` (``payroll.eft.generate`` to read); features ``payroll.core.write`` /
  ``.read``.

Decoder (developer page):

- ``POST eft/decode`` ``{"content": "<file text>"}`` — every record's fields, the totals and the
  problems (``numo9.eft.validator.decode``); nothing is stored or logged. Permission
  ``payroll.eft.generate``; feature ``payroll.core.read``.

Another organisation's run, file or originator is a 404.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.locks import acting_user
from numo9.payroll.models import PayRun
from numo9.payroll.permissions import RUNS_VIEW
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import files, originators, payroll, validator
from .files import EFTRefused
from .models import EFTOriginator, OriginatorPurpose
from .permissions import EFT_GENERATE, EFT_SETTINGS

READ = "payroll.core.read"
WRITE = "payroll.core.write"
#: The largest file the decoder reads (about 3,400 C records of six payments).
DECODE_LIMIT = 5 * 1024 * 1024


def _run(public_id: Any) -> PayRun:
    found: PayRun | None = PayRun.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound(_("There's no pay run with this id in this organisation."))
    return found


def _originator(public_id: Any) -> EFTOriginator:
    found: EFTOriginator | None = (
        EFTOriginator.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("bank_account")
        .first()
        if public_id
        else None
    )
    if found is None:
        raise NotFound(_("There's no EFT originator with this id in this organisation."))
    return found


def refused(error: EFTRefused) -> Response:
    return Response(error.as_dict(), status=status.HTTP_409_CONFLICT)


def invalid(error: ValidationError) -> Response:
    body: dict[str, Any] = {
        field: [str(e.message % e.params if e.params else e.message) for e in errors]
        for field, errors in error.error_dict.items()
    }
    body["codes"] = {
        field: [str(e.code or "") for e in errors] for field, errors in error.error_dict.items()
    }
    return Response(body, status=status.HTTP_400_BAD_REQUEST)


class GenerateSerializer(serializers.Serializer[Any]):
    originator = serializers.UUIDField(required=False, allow_null=True)
    regenerate = serializers.BooleanField(default=False)
    reason = serializers.CharField(allow_blank=True, default="", max_length=300)


def _run_summary(run: PayRun, originator: EFTOriginator | None = None) -> dict[str, Any]:
    return payroll.preview(run, originator)


class RunEFTFileView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_eft_file",
        summary="The direct-deposit file of a pay run: what it holds or would hold",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(_run_summary(_run(public_id)))

    @requires_permission(EFT_GENERATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_eft_file_generate",
        summary="Create the direct-deposit (CPA 005) file of a posted pay run",
        request=GenerateSerializer,
        responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        payload = GenerateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        run = _run(public_id)
        chosen = (
            _originator(data["originator"])
            if data.get("originator")
            else originators.default_for(run.organisation, OriginatorPurpose.PAYROLL)
        )
        try:
            result = payroll.generate(
                run,
                chosen,
                acting_user(),
                regenerate=data["regenerate"],
                reason=data["reason"],
            )
        except EFTRefused as error:
            return refused(error)
        body = {**_run_summary(run, result.file.originator), "created": result.created}
        return Response(body, status=status.HTTP_201_CREATED if result.created else 200)


class RunEFTFileDownloadView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(EFT_GENERATE.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_eft_file_download",
        summary="Download the direct-deposit file of a pay run (counted and audited)",
        responses={(200, "text/plain"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse | Response:
        current = payroll.current_file(_run(public_id))
        if current is None:
            return Response(
                {
                    "code": "eft.payroll.no_file",
                    "detail": _("This pay run has no direct-deposit file yet: create it first."),
                },
                status=status.HTTP_409_CONFLICT,
            )
        content = files.read(current, acting_user())
        response = HttpResponse(content, content_type="text/plain; charset=us-ascii")
        response["Content-Disposition"] = f'attachment; filename="{current.file_name}"'
        response["X-Content-SHA256"] = current.sha256
        response["Cache-Control"] = "no-store"
        return response


class OriginatorSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(required=False, allow_blank=True, max_length=100)
    purpose = serializers.ChoiceField(OriginatorPurpose.choices, required=False)
    bank_account = serializers.UUIDField(required=False, allow_null=True)
    institution = serializers.CharField(required=False, allow_blank=True, max_length=20)
    originator_id = serializers.CharField(required=False, allow_blank=True, max_length=20)
    data_centre = serializers.CharField(required=False, allow_blank=True, max_length=20)
    short_name = serializers.CharField(required=False, allow_blank=True, max_length=60)
    long_name = serializers.CharField(required=False, allow_blank=True, max_length=60)
    return_institution = serializers.CharField(required=False, allow_blank=True, max_length=20)
    return_transit = serializers.CharField(required=False, allow_blank=True, max_length=20)
    return_account = serializers.CharField(required=False, allow_blank=True, max_length=30)
    transaction_code = serializers.CharField(required=False, allow_blank=True, max_length=10)
    currency = serializers.CharField(required=False, max_length=3)
    record_separator = serializers.CharField(required=False, max_length=4)
    unused_segment_fill = serializers.CharField(required=False, max_length=5)
    uppercase = serializers.BooleanField(required=False)
    active = serializers.BooleanField(required=False)
    is_default = serializers.BooleanField(required=False)


def _save(request: Request, row: EFTOriginator | None) -> Response:
    payload = OriginatorSerializer(data=request.data, partial=row is not None)
    payload.is_valid(raise_exception=True)
    organisation = current_org()
    try:
        saved = originators.save_originator(
            organisation, dict(payload.validated_data), acting_user(), originator=row
        )
    except ValidationError as error:
        return invalid(error)
    return Response(
        originators.masked(saved),
        status=status.HTTP_201_CREATED if row is None else status.HTTP_200_OK,
    )


class OriginatorListView(APIView):
    queryset = EFTOriginator._base_manager.none()

    @requires_permission(EFT_GENERATE.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="eft_originators",
        summary="EFT originators of the organisation (masked)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = EFTOriginator.objects.filter(deleted_at__isnull=True).select_related("bank_account")
        purpose = request.query_params.get("purpose")
        if purpose:
            rows = rows.filter(purpose=purpose)
        return Response(
            {"results": [originators.masked(r) for r in rows.order_by("-is_default", "name")]}
        )

    @requires_permission(EFT_SETTINGS.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="eft_originator_create",
        summary="Set up an EFT originator (the bank's EFT service)",
        request=OriginatorSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        return _save(request, None)


class OriginatorDetailView(APIView):
    queryset = EFTOriginator._base_manager.none()

    @requires_permission(EFT_GENERATE.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="eft_originator",
        summary="An EFT originator (masked)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(originators.masked(_originator(public_id)))

    @requires_permission(EFT_SETTINGS.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="eft_originator_update",
        summary="Change an EFT originator",
        request=OriginatorSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        return _save(request, _originator(public_id))

    @requires_permission(EFT_SETTINGS.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="eft_originator_archive",
        summary="Archive an EFT originator (its files stay)",
        responses={204: None},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        originators.archive(_originator(public_id), acting_user())
        return Response(status=status.HTTP_204_NO_CONTENT)


class DecodeSerializer(serializers.Serializer[Any]):
    content = serializers.CharField(trim_whitespace=False, max_length=DECODE_LIMIT)


class DecodeView(APIView):
    queryset = EFTOriginator._base_manager.none()

    @requires_permission(EFT_GENERATE.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="eft_decode",
        summary="Decode a CPA 005 file: every record's fields, totals and problems",
        request=DecodeSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        payload = DecodeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        text: str = payload.validated_data["content"]
        # Non-ASCII characters stay as they are: the validator reports them.
        return Response(validator.decode(text.encode("utf-8")).as_dict())
