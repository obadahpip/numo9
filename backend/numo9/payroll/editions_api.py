"""CRA payroll tables API (N-12-T13): the platform console's editions and the organisation's
read-only view of the tables in use.

Platform console (``/api/v1/platform/payroll-editions…``; platform data, no organisation):

- ``GET  platform/payroll-editions`` — every edition, newest first, with its status, dates, who
  uploaded / activated it and how many problems its validation report holds
  (``platform.console.view``);
- ``POST platform/payroll-editions`` — upload a filled template (multipart ``file``: XLSX, CSV or
  JSON). The same file again → 400 ``payroll.edition.duplicate``; a file that can't be read →
  400 ``payroll.edition.parse`` with the row-level ``errors`` (sheet, row, field, message, code)
  and nothing stored; otherwise 201 with the new edition — **validated** when the semantic checks
  pass, a **draft** with its ``validation_report`` when they don't
  (``platform.payroll_editions.manage``);
- ``GET  platform/payroll-editions/template?kind=xlsx|schema`` — the blank template download
  (N-12-T01) (``platform.console.view``);
- ``GET / DELETE platform/payroll-editions/<id>`` — one edition with its metadata and report /
  delete a draft;
- ``POST platform/payroll-editions/<id>/validate`` — run the checks again on a draft;
  ``…/reopen`` — a validated edition back to draft;
- ``GET  platform/payroll-editions/<id>/diff[?against=<id>]`` — changed values only, against the
  edition in force before it (N-12-T07) or the one named;
- ``POST platform/payroll-editions/<id>/activate`` ``{effective_from?}`` — put it in force
  (N-12-T08: no overlap, supersedes the previous edition, audited, two-person rule: the uploader
  can't activate → 400 ``payroll.edition.same_person``). The activation sends
  ``numo9.payroll.activation.edition_activated`` after commit — the seam N-12-T10 (draft-run
  recompute) connects to; nothing else here recomputes runs.

Organisation (``GET /api/v1/o/<org>/payroll/editions?date=``; permission ``payroll.constants.view``,
feature ``payroll.core.read``): the edition in use per jurisdiction (federal + the 13 provinces and
territories) on the date (default today) and the editions in force over time with their effective
dates — the "Tables in use" panel of payroll settings (N-12-T15). Drafts and validated editions
are never shown to organisations.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.rbac.drf import requires_permission
from numo9.rbac.permissions import CONSOLE_VIEW

from .activation import activate_edition
from .diff import diff_editions, previous_edition
from .edition_template import build_template_workbook, schema_text
from .editions import reopen_edition, upload_edition, validate_edition
from .jurisdictions import ALL_JURISDICTIONS, Jurisdiction
from .models import (
    FIGURE_MODELS,
    IN_FORCE_STATUSES,
    EditionStatus,
    PayrollEdition,
    PayrollError,
)
from .permissions import CONSTANTS_VIEW, EDITIONS_MANAGE
from .resolver import edition_for

READ = "payroll.core.read"
#: Largest file accepted (the parser refuses more than 25 MB of spreadsheet anyway).
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


# ---- JSON forms ------------------------------------------------------------------------------


def _person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"name": user.name or user.email, "email": user.email}


def _day(value: dt.date | None) -> str | None:
    return value.isoformat() if value is not None else None


def _moment(value: dt.datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def edition_summary(edition: PayrollEdition) -> dict[str, Any]:
    """The fields organisations may see: name, tax year, the days it is in force."""
    return {
        "id": str(edition.public_id),
        "name": edition.name,
        "tax_year": edition.tax_year,
        "effective_from": _day(edition.effective_from),
        "effective_until": _day(edition.effective_until),
        "status": edition.status,
        "status_label": str(EditionStatus(edition.status).label),
    }


def edition_json(edition: PayrollEdition, user: Any = None) -> dict[str, Any]:
    """The console's row: the summary plus the file, the people and the report size."""
    report = edition.validation_report or []
    metadata = edition.metadata or {}
    is_uploader = (
        user is not None
        and edition.uploaded_by_id is not None
        and edition.uploaded_by_id == getattr(user, "pk", None)
    )
    return {
        **edition_summary(edition),
        "source_name": edition.source_name,
        "source_format": edition.source_format,
        "checksum": edition.checksum,
        "confirmed": str(metadata.get("confirmed", "")).strip().lower() == "yes",
        "uploaded_by": _person(edition.uploaded_by),
        "uploaded_at": _moment(edition.created_at),
        "validated_at": _moment(edition.validated_at),
        "activated_by": _person(edition.activated_by),
        "activated_at": _moment(edition.activated_at),
        "superseded_at": _moment(edition.superseded_at),
        "problems": len(report),
        # The two-person rule, for the console's Activate button (the API checks it again).
        "can_activate": edition.status == EditionStatus.VALIDATED and not is_uploader,
        "uploaded_by_you": is_uploader,
    }


def edition_detail(edition: PayrollEdition, user: Any = None) -> dict[str, Any]:
    return {
        **edition_json(edition, user),
        "metadata": edition.metadata or {},
        "validation_report": edition.validation_report or [],
        "figures": {
            model._meta.model_name: model.objects.filter(edition=edition).count()
            for model in FIGURE_MODELS
        },
    }


def refusal(error: PayrollError, http_status: int = status.HTTP_400_BAD_REQUEST) -> Response:
    """``{"<field>": [message], "code": …}`` — the payroll APIs' refusal shape (N-01-T06)."""
    field, errors = next(iter(error.error_dict.items()))
    first = errors[0]
    message = str(first.message % (first.params or {})) if first.params else str(first.message)
    return Response({field: [message], "code": str(first.code)}, status=http_status)


def _bad(field: str, message: str, code: str) -> Response:
    return Response({field: [message], "code": code}, status=status.HTTP_400_BAD_REQUEST)


def _edition(public_id: Any) -> PayrollEdition:
    edition = (
        PayrollEdition._base_manager.select_related("uploaded_by", "activated_by")
        .filter(public_id=public_id)
        .first()
    )
    if edition is None:
        raise NotFound
    return edition


def _parse_date(raw: str, field: str) -> dt.date | Response:
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        return _bad(
            field,
            _("“%(value)s” isn't a date. Write it as YYYY-MM-DD.") % {"value": raw[:40]},
            f"payroll.edition.{field}",
        )


# ---- platform console ------------------------------------------------------------------------


class PlatformEditionListView(APIView):
    required_feature = CORE
    parser_classes = [MultiPartParser]

    @requires_permission(CONSOLE_VIEW.key)
    @extend_schema(
        operation_id="platform_payroll_editions_list",
        summary="Every CRA payroll edition with its status, dates and validation problems",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        editions = PayrollEdition._base_manager.select_related(
            "uploaded_by", "activated_by"
        ).order_by("-tax_year", "-effective_from", "-created_at")
        return Response({"editions": [edition_json(e, request.user) for e in editions]})

    @requires_permission(EDITIONS_MANAGE.key)
    @extend_schema(
        operation_id="platform_payroll_editions_upload",
        summary="Upload a filled edition template (XLSX, CSV or JSON): parsed and validated",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request) -> Response:
        upload = request.FILES.get("file")
        if upload is None:
            return _bad(
                "file",
                _("Choose the filled edition template (XLSX, CSV or JSON)."),
                "payroll.edition.file",
            )
        if upload.size is not None and upload.size > MAX_UPLOAD_BYTES:
            return _bad(
                "file",
                _("The file is larger than 25 MB. An edition template is far smaller: check it."),
                "payroll.edition.file",
            )
        try:
            result = upload_edition(upload.read(), upload.name or "edition", request.user)
        except PayrollError as error:
            return refusal(error)
        if result.edition is None:
            return Response(
                {
                    "file": [
                        _(
                            "The file couldn't be read as an edition template: fix the rows "
                            "listed and upload it again. Nothing was stored."
                        )
                    ],
                    "code": "payroll.edition.parse",
                    "errors": result.report,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            edition_detail(_edition(result.edition.public_id), request.user),
            status=status.HTTP_201_CREATED,
        )


class PlatformEditionTemplateView(APIView):
    required_feature = CORE

    @requires_permission(CONSOLE_VIEW.key)
    @extend_schema(
        operation_id="platform_payroll_editions_template",
        summary="Download the blank edition template (XLSX) or its JSON schema",
        parameters=[OpenApiParameter("kind", OpenApiTypes.STR, enum=["xlsx", "schema"])],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request) -> HttpResponse:
        kind = request.query_params.get("kind", "xlsx")
        if kind == "schema":
            response = HttpResponse(schema_text(), content_type="application/schema+json")
            name = "numo9-payroll-edition.schema.json"
        elif kind == "xlsx":
            response = HttpResponse(
                build_template_workbook(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            name = "numo9-payroll-edition-template.xlsx"
        else:
            return _bad("kind", _("Choose xlsx or schema."), "payroll.edition.template_format")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class PlatformEditionDetailView(APIView):
    required_feature = CORE

    @requires_permission(CONSOLE_VIEW.key)
    @extend_schema(
        operation_id="platform_payroll_editions_detail",
        summary="One edition: metadata, validation report (row-level) and figure counts",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(edition_detail(_edition(public_id), request.user))

    @requires_permission(EDITIONS_MANAGE.key)
    @extend_schema(
        operation_id="platform_payroll_editions_delete",
        summary="Delete a draft edition and its figures (validated: reopen first)",
        responses={204: None, 400: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, public_id: Any) -> Response:
        edition = _edition(public_id)
        try:
            edition.delete()
        except PayrollError as error:
            return refusal(error)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlatformEditionValidateView(APIView):
    required_feature = CORE

    @requires_permission(EDITIONS_MANAGE.key)
    @extend_schema(
        operation_id="platform_payroll_editions_validate",
        summary="Run the semantic checks on a draft again (clean → validated)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, public_id: Any) -> Response:
        edition = _edition(public_id)
        try:
            validate_edition(edition)
        except PayrollError as error:
            return refusal(error)
        return Response(edition_detail(edition, request.user))


class PlatformEditionReopenView(APIView):
    required_feature = CORE

    @requires_permission(EDITIONS_MANAGE.key)
    @extend_schema(
        operation_id="platform_payroll_editions_reopen",
        summary="A validated edition back to draft (before activation only)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, public_id: Any) -> Response:
        edition = _edition(public_id)
        try:
            reopen_edition(edition)
        except PayrollError as error:
            return refusal(error)
        return Response(edition_detail(edition, request.user))


class PlatformEditionDiffView(APIView):
    required_feature = CORE

    @requires_permission(CONSOLE_VIEW.key)
    @extend_schema(
        operation_id="platform_payroll_editions_diff",
        summary="Changed values only, against the edition in force before it (or ?against=)",
        parameters=[OpenApiParameter("against", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, public_id: Any) -> Response:
        edition = _edition(public_id)
        against = request.query_params.get("against")
        if against:
            try:
                previous: PayrollEdition | None = _edition(against)
            except (NotFound, ValueError, DjangoValidationError):
                return _bad(
                    "against",
                    _("Choose an edition to compare with."),
                    "payroll.edition.against",
                )
        else:
            previous = previous_edition(edition)
        entries = diff_editions(edition, previous)
        return Response(
            {
                "edition": edition_summary(edition),
                "previous": edition_summary(previous) if previous is not None else None,
                "changes": [entry.as_dict() for entry in entries],
                "counts": {
                    change: sum(1 for e in entries if e.change == change)
                    for change in ("changed", "added", "removed")
                },
            }
        )


class PlatformEditionActivateView(APIView):
    required_feature = CORE
    parser_classes = [JSONParser]

    @requires_permission(EDITIONS_MANAGE.key)
    @extend_schema(
        operation_id="platform_payroll_editions_activate",
        summary="Activate a validated edition from an effective date (supersedes the previous)",
        request={"application/json": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, public_id: Any) -> Response:
        edition = _edition(public_id)
        body: Any = request.data if isinstance(request.data, dict) else {}
        raw = str(body.get("effective_from") or "").strip()
        effective_from: dt.date | None = None
        if raw:
            parsed = _parse_date(raw, "effective_from")
            if isinstance(parsed, Response):
                return parsed
            effective_from = parsed
        before = {
            e.pk
            for e in PayrollEdition._base_manager.filter(status=EditionStatus.ACTIVE).exclude(
                pk=edition.pk
            )
        }
        try:
            activate_edition(edition, effective_from, activated_by=request.user)
        except PayrollError as error:
            return refusal(error)
        except IntegrityError:
            return _bad(
                "effective_from",
                _("Another payroll edition is already in force on some of these days."),
                "payroll.edition.overlap",
            )
        superseded = PayrollEdition._base_manager.filter(
            pk__in=before, status=EditionStatus.SUPERSEDED
        ).order_by("effective_from")
        return Response(
            {
                **edition_detail(_edition(edition.public_id), request.user),
                "superseded": [edition_summary(e) for e in superseded],
            }
        )


# ---- organisation: tables in use -------------------------------------------------------------


class OrgEditionsView(APIView):
    queryset = PayrollEdition._base_manager.none()

    @requires_permission(CONSTANTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_editions",
        summary="The CRA tables in use per jurisdiction on a date and the editions in force",
        parameters=[
            OpenApiParameter("date", OpenApiTypes.DATE, description="Default today"),
        ],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        raw = request.query_params.get("date") or ""
        if raw:
            parsed = _parse_date(raw, "date")
            if isinstance(parsed, Response):
                return parsed
            day = parsed
        else:
            day = timezone.localdate()
        try:
            current: PayrollEdition | None = edition_for("FED", day)
        except PayrollError:
            current = None
        in_force = [
            e
            for e in PayrollEdition._base_manager.filter(status__in=IN_FORCE_STATUSES).order_by(
                "-effective_from", "-activated_at"
            )
            # A fully replaced edition (empty period) was never used: not shown.
            if e.effective_until is None or e.effective_until > e.effective_from
        ]
        summary = edition_summary(current) if current is not None else None
        return Response(
            {
                "date": day.isoformat(),
                "in_use": [
                    {
                        "jurisdiction": code,
                        "jurisdiction_label": str(Jurisdiction(code).label),
                        "edition": summary,
                    }
                    for code in ALL_JURISDICTIONS
                ],
                "editions": [
                    {**edition_summary(e), "in_use": current is not None and e.pk == current.pk}
                    for e in in_force
                ],
            }
        )
