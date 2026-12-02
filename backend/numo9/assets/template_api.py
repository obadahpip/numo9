"""Client depreciation templates API (I-04-T08), under ``/api/v1/o/<org>/assets/templates``.

- ``GET templates`` — the versions visible here (the organisation's template and the templates of
  the practices serving it), newest first, with ``active`` (per tax year, the version that applies
  at each level), the acting practice and what the person may do (``can_manage``,
  ``can_manage_practice``);
- ``POST templates/validate`` (multipart, nothing saved) — ``file`` (CSV or XLSX), ``example``
  (the worked-example CSV when the file is a CSV), ``columns`` / ``example_columns`` (JSON
  ``{header: field}``; omitted → suggested from the headers), ``tax_year``, ``scope``
  (``organisation`` — default — or ``practice``): the headers, mappings and fields (the Map step),
  the typed rows, every error with its row and column, file problems, the example and the
  **self-test** with its diff (the Review step);
- ``POST templates/validate/errors.xlsx`` — the same input, the errors as an XLSX download;
- ``POST templates`` — the same input: a valid file becomes a **draft** version (201); an invalid
  one 400 with the report;
- ``GET templates/<id>`` — a version with its rows, example and self-test;
- ``POST templates/<id>/publish`` — publish a draft (self-test re-run; the year's previous version
  superseded): 200; refusals 409 ``{code, detail, self_test?}``;
- ``GET templates/<id>/compare?with=<id>`` — two versions side by side, row by row;
- ``GET templates/<id>/apply-preview`` — the existing assets the version would change (nothing
  changes); ``POST templates/<id>/apply`` ``{asset_ids}`` — confirm: one background job (202).

Features ``accounting.fixed_assets.read`` / ``.write``. Permissions: ``assets.view`` to read,
``assets.templates`` (Owner, Admin, Practice admin) to validate, save, publish and apply; a
**practice** template (``scope=practice``, or publishing a practice version) also needs
``practice.settings.manage`` in the acting practice (``X-Numo9-Practice`` or the single practice
of the person serving the organisation) — otherwise 403 ``permission.denied``; no acting practice
→ 400. A version of another organisation, or of a practice that doesn't serve this one → 404.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import HttpResponse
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
from numo9.i18n import errors
from numo9.i18n.errors import api_error
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm, has_practice_perm
from numo9.tenancy.context import acting_practice, current_org

from .api import READ, WRITE
from .permissions import ASSETS_TEMPLATES, ASSETS_VIEW
from .template_apply import apply_preview, start_apply
from .template_models import (
    MAX_TAX_YEAR,
    MIN_TAX_YEAR,
    TemplateScope,
    TemplateVersion,
)
from .template_parser import EXAMPLE_IMPORT, TEMPLATE_IMPORT, ParsedTemplate, parse_template
from .template_selftest import SelfTestFailed, self_test
from .template_validation import TemplateReport, validate_template
from .templates import (
    TemplateRefused,
    active_version_ids,
    create_draft,
    publish,
    serving_practices,
)

#: The practice permission a practice template also needs.
PRACTICE_SETTINGS = "practice.settings.manage"
MAX_ROWS = 500
ROW_FIELDS = (
    "category",
    "label",
    "book_method",
    "rate",
    "life_months",
    "convention",
    "residual_pct",
    "cca_class_no",
    "half_year_rule",
)


# ---- helpers -----------------------------------------------------------------------------------


def _organisation() -> Any:
    organisation = current_org()
    if organisation is None:
        raise NotFound()
    return organisation


def _visible() -> Any:
    organisation = _organisation()
    practices = [p.pk for p in serving_practices(organisation)]
    return TemplateVersion.objects.filter(
        Q(template__organisation=organisation) | Q(template__practice_id__in=practices)
    ).select_related("template", "template__practice", "created_by", "published_by")


def one_version(public_id: Any) -> TemplateVersion:
    found: TemplateVersion | None = _visible().filter(public_id=public_id).first()
    if found is None:
        raise NotFound(_("That depreciation template doesn't exist."))
    return found


def _practice_denied() -> Exception:
    return api_error(
        errors.PERMISSION_DENIED, action=_("manage the practice's depreciation templates")
    )


def check_practice(request: Request, practice: Any = None) -> Any:
    """The acting practice, when the person may manage its templates."""
    acting = acting_practice()
    if acting is None:
        raise ValidationError(
            {
                "scope": [
                    serializers.ErrorDetail(
                        _("Work through your practice to manage its depreciation templates."),
                        code="assets.templates.no_practice",
                    )
                ]
            }
        )
    if practice is not None and acting.pk != practice.pk:
        raise _practice_denied()
    if not has_practice_perm(request.user, acting, PRACTICE_SETTINGS):
        raise _practice_denied()
    return acting


def person(user: Any) -> dict[str, str] | None:
    return None if user is None else {"name": user.name or user.email}


def version_json(version: TemplateVersion, active: set[int] | None = None) -> dict[str, Any]:
    template = version.template
    owner = template.practice if template.practice_id else template.organisation
    result = version.self_test or {}
    return {
        "id": str(version.public_id),
        "number": version.number,
        "label": version.label,
        "tax_year": version.tax_year,
        "status": version.status,
        "status_label": str(version.get_status_display()),
        "level": template.scope,
        "level_label": str(template.get_scope_display()),
        "owner": getattr(owner, "name", ""),
        "source_filename": version.source_filename,
        "created_at": version.created_at,
        "created_by": person(version.created_by),
        "published_at": version.published_at,
        "published_by": person(version.published_by),
        "superseded_at": version.superseded_at,
        "self_test": {"status": result.get("status", ""), "message": result.get("message", "")},
        "active": bool(active and version.pk in active),
    }


def row_json(row: Any) -> dict[str, Any]:
    rate = getattr(row, "rate", None)
    return {
        "row": getattr(row, "row_number", None) or getattr(row, "number", None),
        "category": row.category,
        "label": row.label,
        "book_method": row.book_method,
        "rate": f"{rate:.2f}" if rate is not None else None,
        "life_months": row.life_months,
        "convention": row.convention,
        "residual_pct": f"{row.residual_pct:.2f}",
        "cca_class_no": row.cca_class_no,
        "half_year_rule": row.half_year_rule,
    }


def detail_json(version: TemplateVersion) -> dict[str, Any]:
    return {
        **version_json(version),
        "rows": [row_json(r) for r in version.rows.all()],
        "example": version.example,
        "self_test": version.self_test,
        "mapping": version.mapping,
    }


def _json_field(form: Any, name: str) -> dict[str, str] | None:
    raw = form.get(name)
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except ValueError:
        raise ValidationError({name: [_("The mapping isn't readable.")]}) from None
    if not isinstance(value, dict):
        raise ValidationError({name: [_("The mapping isn't readable.")]})
    return value


class UploadSerializer(serializers.Serializer[Any]):
    tax_year = serializers.IntegerField(min_value=MIN_TAX_YEAR, max_value=MAX_TAX_YEAR)
    scope = serializers.ChoiceField(
        choices=TemplateScope.choices, default=TemplateScope.ORGANISATION
    )


def read_upload(request: Request) -> tuple[ParsedTemplate, TemplateReport, dict[str, Any]]:
    """Parse and validate the multipart upload (module docstring)."""
    form: Any = request.data
    incoming = UploadSerializer(
        data={"tax_year": form.get("tax_year"), "scope": form.get("scope") or "organisation"}
    )
    incoming.is_valid(raise_exception=True)
    options = dict(incoming.validated_data)
    if options["scope"] == TemplateScope.PRACTICE:
        options["practice"] = check_practice(request)
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError({"file": [_("Choose a CSV or Excel file.")]})
    example = request.FILES.get("example")
    try:
        parsed = parse_template(
            upload.read(),
            upload.name or "template.csv",
            columns=_json_field(form, "columns"),
            example_data=example.read() if example is not None else None,
            example_filename=example.name or "" if example is not None else "",
            example_columns=_json_field(form, "example_columns"),
        )
    except DjangoValidationError as error:
        raise ValidationError({"file": list(error.messages)}) from None
    if len(parsed.rows) > MAX_ROWS:
        raise ValidationError(
            {"file": [_("A template has at most %(max)d classes.") % {"max": MAX_ROWS}]}
        )
    return parsed, validate_template(parsed, options["tax_year"]), options


def report_json(parsed: ParsedTemplate, report: TemplateReport) -> dict[str, Any]:
    result = self_test(report.rows, report.example)
    return {
        "ok": report.ok,
        "publishable": report.ok and result.ok,
        "tax_year": report.tax_year,
        "filename": parsed.filename,
        "headers": list(parsed.headers),
        "columns": parsed.columns,
        "fields": [
            {"key": f.key, "label": str(f.label), "required": f.required}
            for f in TEMPLATE_IMPORT.fields
        ],
        "example_headers": list(parsed.example_headers),
        "example_columns": parsed.example_columns,
        "example_fields": [
            {"key": f.key, "label": str(f.label), "required": f.required}
            for f in EXAMPLE_IMPORT.fields
        ],
        "row_count": report.row_count,
        "rows": [row_json(r) for r in report.rows],
        "errors": [e.as_json() for e in report.errors],
        "problems": [
            {"sheet": p.sheet, "code": p.code, "message": p.message} for p in report.problems
        ],
        "example": report.example.as_json() if report.example else None,
        "self_test": result.as_json(),
    }


def conflict(code: str, detail: str, **extra: Any) -> Response:
    return Response({"code": code, "detail": detail, **extra}, status=status.HTTP_409_CONFLICT)


# ---- views -------------------------------------------------------------------------------------


class TemplateListView(APIView):
    parser_classes = [MultiPartParser]

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_templates",
        summary="Depreciation template versions here (organisation and practice), active per year",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = _organisation()
        versions = list(_visible().order_by("-tax_year", "template__scope", "-number")[:200])
        years = sorted({v.tax_year for v in versions}, reverse=True)
        active = active_version_ids(organisation, years)
        active_ids = {pk for levels in active.values() for pk in levels.values()}
        by_pk = {v.pk: str(v.public_id) for v in versions}
        practice = acting_practice()
        return Response(
            {
                "results": [version_json(v, active_ids) for v in versions],
                "active": [
                    {
                        "tax_year": year,
                        "organisation": by_pk.get(levels.get("organisation", 0)),
                        "practice": by_pk.get(levels.get("practice", 0)),
                    }
                    for year, levels in active.items()
                ],
                "practice": (
                    {"id": str(practice.public_id), "name": practice.name} if practice else None
                ),
                "can_manage": has_perm(request.user, organisation, ASSETS_TEMPLATES.key),
                "can_manage_practice": bool(
                    practice and has_practice_perm(request.user, practice, PRACTICE_SETTINGS)
                ),
            }
        )

    @requires_permission(ASSETS_TEMPLATES.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_templates_create",
        summary="Save a validated template file as a draft version",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        parsed, report, options = read_upload(request)
        if not report.ok:
            return Response(report_json(parsed, report), status=status.HTTP_400_BAD_REQUEST)
        owner = (
            {"practice": options["practice"]}
            if options["scope"] == TemplateScope.PRACTICE
            else {"organisation": _organisation()}
        )
        version = create_draft(
            parsed, report, tax_year=options["tax_year"], user=request.user, **owner
        )
        return Response(detail_json(one_version(version.public_id)), status=201)


class TemplateValidateView(APIView):
    parser_classes = [MultiPartParser]

    @requires_permission(ASSETS_TEMPLATES.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_templates_validate",
        summary="Validate a template file: mapping, row errors, worked-example self-test (dry run)",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        parsed, report, _options = read_upload(request)
        return Response(report_json(parsed, report))


class TemplateErrorsView(APIView):
    parser_classes = [MultiPartParser]

    @requires_permission(ASSETS_TEMPLATES.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_templates_errors",
        summary="The template file's errors as an XLSX download",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={(200, "application/vnd.ms-excel"): OpenApiTypes.BINARY},
    )
    def post(self, request: Request, org: Any) -> HttpResponse:
        _parsed, report, _options = read_upload(request)
        response = HttpResponse(
            report.errors_xlsx(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="template-errors.xlsx"'
        return response


class TemplateDetailView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_template",
        summary="A depreciation template version with its rows, example and self-test",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(detail_json(one_version(public_id)))


class TemplatePublishView(APIView):
    @requires_permission(ASSETS_TEMPLATES.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_template_publish",
        summary="Publish a draft version (example re-checked; the year's version superseded)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        version = one_version(public_id)
        if version.template.practice_id is not None:
            check_practice(request, version.template.practice)
        try:
            publish(version, user=request.user)
        except SelfTestFailed as failed:
            return conflict(str(failed.code), failed.messages[0], self_test=failed.result.as_json())
        except TemplateRefused as refused:
            return conflict(str(refused.code), refused.messages[0])
        return Response(detail_json(one_version(public_id)))


class TemplateCompareView(APIView):
    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_template_compare",
        summary="Two depreciation template versions side by side, row by row",
        parameters=[OpenApiParameter("with", OpenApiTypes.UUID, required=True)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        left = one_version(public_id)
        other = request.query_params.get("with") or ""
        try:
            right = one_version(other)
        except (NotFound, DjangoValidationError, ValueError):
            raise ValidationError({"with": [_("Choose a version to compare with.")]}) from None
        left_rows = {r.category.casefold(): row_json(r) for r in left.rows.all()}
        right_rows = {r.category.casefold(): row_json(r) for r in right.rows.all()}
        keys = list(left_rows) + [k for k in right_rows if k not in left_rows]
        compared = []
        for key in keys:
            a, b = left_rows.get(key), right_rows.get(key)
            changed = [
                f for f in ROW_FIELDS[1:] if f != "label" and (a or {}).get(f) != (b or {}).get(f)
            ]
            compared.append(
                {
                    "category": (a or b or {}).get("category"),
                    "left": a,
                    "right": b,
                    "changed": changed if a and b else [],
                    "status": "same"
                    if a and b and not changed
                    else ("changed" if a and b else ("removed" if a else "added")),
                }
            )
        return Response(
            {"left": version_json(left), "right": version_json(right), "rows": compared}
        )


class ApplySerializer(serializers.Serializer[Any]):
    asset_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class TemplateApplyPreviewView(APIView):
    @requires_permission(ASSETS_TEMPLATES.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_template_apply_preview",
        summary="Existing assets the version would change, before and after (nothing changes)",
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        version = one_version(public_id)
        try:
            lines = apply_preview(version, _organisation())
        except TemplateRefused as refused:
            return conflict(str(refused.code), refused.messages[0])
        return Response({"count": len(lines), "lines": [line.as_json() for line in lines]})


class TemplateApplyView(APIView):
    @requires_permission(ASSETS_TEMPLATES.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_template_apply",
        summary="Apply the version to the previewed assets: one background job",
        request=ApplySerializer,
        responses={202: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        version = one_version(public_id)
        incoming = ApplySerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            run = start_apply(
                version,
                _organisation(),
                [str(i) for i in incoming.validated_data["asset_ids"]],
                user=request.user,
            )
        except TemplateRefused as refused:
            return conflict(str(refused.code), refused.messages[0])
        return Response(
            {"job": {"id": str(run.public_id), "status": run.status}},
            status=status.HTTP_202_ACCEPTED,
        )
