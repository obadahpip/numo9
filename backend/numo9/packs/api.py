"""Management packs and engagement templates API (K-06-T08), under ``/api/v1/o/<org>/``.

Packs:

- ``GET reports/packs`` — the pack definitions (newest change first) with their last run;
  ``POST`` one (``name``, ``description``, ``sections`` [{key, title, options}], ``options``,
  ``default_params``) → 201;
- ``GET reports/packs/sections`` — the section registry for the builder's palette: every type
  (key, label, description, options, owner app, group, ``available`` for the package) and the
  reports a ``report`` section can show (id, name, ``available``);
- ``GET`` / ``PUT`` / ``DELETE reports/packs/<id>`` — one definition / replace it / remove it
  (soft; its runs stay);
- ``GET reports/packs/<id>/runs`` — its runs, newest first; ``POST`` (``date_from``,
  ``date_to``, ``book``; empty = the definition's defaults) — Generate: 202 with the queued run
  (a background job, K-06-T06);
- ``GET reports/packs/runs/<id>`` — a run (status, state, period, snapshot, pages, error, job);
  ``GET reports/packs/runs/<id>/file`` — its PDF; ``POST reports/packs/runs/<id>/publish`` —
  publish (K-06-T07; 409 ``packs.run.published`` / ``packs.run.not_ready`` /
  ``packs.legal_name_required``).

Engagement templates (K-06-T03 … T05):

- ``GET reports/engagement-templates`` (``type``, ``language``) — Numo9's versions and those of
  the practices serving this organisation, each with ``in_use`` (what packs of this organisation
  print) and its placeholders scan; ``POST`` ``{base}`` — the acting practice's next draft copied
  from ``base`` → 201;
- ``GET reports/engagement-templates/placeholders`` — the placeholders with their labels and this
  organisation's values (the editor's chips);
- ``GET`` / ``PUT`` (``name``, ``body``) / ``DELETE reports/engagement-templates/<id>`` — a
  version / edit a practice draft / delete a practice draft;
- ``POST reports/engagement-templates/<id>/publish`` — publish a practice draft (an unknown
  placeholder → 400 ``packs.template.unknown_placeholder``; not a draft → 409);
- ``POST reports/engagement-templates/<id>/preview`` (optional ``body``) — the text rendered for
  this organisation (last financial year): blocks, unknown and missing placeholders.

Feature ``accounting.reports.read``. Permissions: reading and generating ``reports.reports.view``;
writing definitions, publishing runs and editing templates ``reports.layouts.manage``; a practice
template also needs ``practice.settings.manage`` in the acting practice (``X-Numo9-Practice``) —
otherwise 403; Numo9's versions are never editable. Another organisation's pack or run, or another
practice's template, is a 404.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.i18n import errors
from numo9.i18n.errors import api_error
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_practice_perm
from numo9.reports.permissions import LAYOUTS_MANAGE, REPORTS_VIEW
from numo9.tenancy.context import acting_practice, current_org
from numo9.tenancy.models import Organisation

from .models import PackDefinition, PackRun
from .placeholders import PLACEHOLDERS, TemplateInvalid, render, scan, values_for
from .template_models import EngagementTemplate, TemplateImmutable, TemplateScope

FEATURE = "accounting.reports.read"
PRACTICE_SETTINGS = "practice.settings.manage"


def _org() -> Organisation:
    organisation = current_org()
    if organisation is None:
        raise NotFound(_("There's no such organisation."))
    return organisation


def _user(request: Request) -> Any:
    return request.user if request.user.is_authenticated else None


def _conflict(error: DjangoValidationError) -> Response:
    codes = [getattr(e, "code", None) for e in getattr(error, "error_list", [error])]
    return Response(
        {"code": codes[0] or "packs.conflict", "detail": " ".join(error.messages)},
        status=status.HTTP_409_CONFLICT,
    )


def _person(user: Any) -> dict[str, str] | None:
    return None if user is None else {"name": user.name or user.email}


# ---- bodies ------------------------------------------------------------------------------------


def run_body(run: PackRun) -> dict[str, Any]:
    job = run.job_run
    return {
        "id": str(run.public_id),
        "pack": str(run.definition.public_id),
        "status": run.status,
        "state": run.state,
        "params": run.params,
        "snapshot_at": run.snapshot_at.isoformat() if run.snapshot_at else None,
        "pages": run.page_count,
        "file_name": run.file_name or None,
        "file_size": run.file_size,
        "duration_ms": run.duration_ms,
        "error": {"code": run.error_code, "detail": run.error} if run.error_code else None,
        "job": None
        if job is None
        else {
            "id": str(job.public_id),
            "status": job.status,
            "done": job.progress_done,
            "total": job.progress_total,
        },
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "created_by": _person(run.created_by),
        "published_at": run.published_at.isoformat() if run.published_at else None,
        "published_by": _person(run.published_by),
    }


def definition_body(item: PackDefinition, last: PackRun | None = None) -> dict[str, Any]:
    return {
        "id": str(item.public_id),
        "name": item.name,
        "description": item.description,
        "sections": item.sections,
        "options": item.options,
        "default_params": item.default_params,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        "last_run": run_body(last) if last is not None else None,
    }


def template_body(item: EngagementTemplate, in_use: set[int] | None = None) -> dict[str, Any]:
    found = scan(item.body)
    return {
        "id": str(item.public_id),
        "type": item.type,
        "type_label": str(item.get_type_display()),
        "scope": item.scope,
        "practice": None
        if item.practice is None
        else {"id": str(item.practice.public_id), "name": item.practice.name},
        "language": item.language,
        "version": item.version,
        "label": item.label,
        "name": item.name,
        "body": item.body,
        "status": item.status,
        "review_status": item.review_status,
        "based_on": None if item.based_on is None else str(item.based_on.public_id),
        "in_use": item.pk in (in_use or set()),
        "placeholders": {
            "used": list(found.used),
            "unknown": [u.as_dict() for u in found.unknown],
        },
        "published_at": item.published_at.isoformat() if item.published_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


# ---- input -------------------------------------------------------------------------------------


class DefinitionSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    sections = serializers.ListField(child=serializers.DictField(), max_length=60, default=list)
    options = serializers.DictField(required=False, default=dict)
    default_params = serializers.DictField(required=False, default=dict)


class GenerateSerializer(serializers.Serializer[Any]):
    date_from = serializers.DateField(required=False, allow_null=True, default=None)
    date_to = serializers.DateField(required=False, allow_null=True, default=None)
    book = serializers.ChoiceField(
        choices=[("accounting", "accounting"), ("tax", "tax")], required=False, allow_null=True
    )


class TemplateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200, required=False)
    body = serializers.CharField(max_length=50_000, required=False, allow_blank=True)


class NewDraftSerializer(serializers.Serializer[Any]):
    base = serializers.UUIDField()


class PreviewSerializer(serializers.Serializer[Any]):
    body = serializers.CharField(max_length=50_000, required=False, allow_blank=True)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


# ---- packs -------------------------------------------------------------------------------------


def _definition(public_id: Any) -> PackDefinition:
    found: PackDefinition | None = PackDefinition.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound(_("There's no such pack."))
    return found


def _run(public_id: Any) -> PackRun:
    found: PackRun | None = (
        PackRun.objects.filter(public_id=public_id)
        .select_related("definition", "job_run", "created_by", "published_by")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no such pack run."))
    return found


def _save_definition(item: PackDefinition, data: dict[str, Any]) -> PackDefinition:
    item.name = data["name"].strip()
    item.description = data.get("description") or ""
    item.sections = data.get("sections") or []
    item.options = data.get("options") or {}
    item.default_params = data.get("default_params") or {}
    taken = PackDefinition.objects.filter(name__iexact=item.name, deleted_at__isnull=True).exclude(
        pk=item.pk
    )
    if taken.exists():
        raise ValidationError({"name": [_("A pack with this name already exists.")]})
    try:
        item.full_clean(exclude=["organisation", "created_by"], validate_constraints=False)
    except DjangoValidationError as error:
        raise drf_errors(error) from None
    item.save()
    return item


class PackListView(APIView):
    queryset = PackDefinition._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_list", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        items = list(PackDefinition.objects.filter(deleted_at__isnull=True).order_by("name"))
        last: dict[int, PackRun] = {}
        for run in (
            PackRun.objects.filter(definition__in=items)
            .select_related("definition", "job_run", "created_by", "published_by")
            .order_by("-created_at", "-pk")
        ):
            last.setdefault(run.definition_id, run)
        return Response({"results": [definition_body(i, last.get(i.pk)) for i in items]})

    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_create", request=DefinitionSerializer, responses={201: dict})
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(DefinitionSerializer, request.data)
        item = _save_definition(
            PackDefinition(organisation=_org(), created_by=_user(request)), data
        )
        return Response(definition_body(item), status=status.HTTP_201_CREATED)


class PackSectionsView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_sections", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        from numo9.catalogue.entitlements import get_resolver
        from numo9.reports.engine import registry as reports

        from .builtin_sections import PACK_REPORTS
        from .sections import registry

        resolver = get_resolver()
        organisation = _org()

        def available(key: str | None) -> bool:
            return key is None or bool(resolver.allows(organisation, key))

        return Response(
            {
                "sections": [{**s.summary(), "available": available(s.feature)} for s in registry],
                "reports": [
                    {
                        "id": r,
                        "name": str(reports.get(r).name),
                        "available": available(reports.get(r).feature),
                    }
                    for r in PACK_REPORTS
                    if r in reports
                ],
            }
        )


class PackDetailView(APIView):
    queryset = PackDefinition._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_get", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _definition(public_id)
        last = item.runs.select_related("job_run", "created_by", "published_by").first()
        return Response(definition_body(item, last))

    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_update", request=DefinitionSerializer, responses={200: dict})
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _definition(public_id)
        data = _valid(DefinitionSerializer, request.data)
        return Response(definition_body(_save_definition(item, data)))

    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _definition(public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PackRunsView(APIView):
    queryset = PackDefinition._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_runs", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _definition(public_id)
        runs = item.runs.select_related("definition", "job_run", "created_by", "published_by")
        return Response({"results": [run_body(r) for r in runs[:50]]})

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_generate", request=GenerateSerializer, responses={202: dict})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .generator import start_generation

        item = _definition(public_id)
        data = _valid(GenerateSerializer, request.data)
        try:
            run = start_generation(
                item,
                user=_user(request),
                date_from=data.get("date_from"),
                date_to=data.get("date_to"),
                book=data.get("book"),
            )
        except ValueError as error:
            return Response(
                {"code": "packs.params.invalid", "detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(run_body(_run(run.public_id)), status=status.HTTP_202_ACCEPTED)


class PackRunDetailView(APIView):
    queryset = PackRun._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_run_get", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(run_body(_run(public_id)))


class PackRunFileView(APIView):
    queryset = PackRun._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_run_file", responses={200: bytes})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        from numo9.files import storage

        run = _run(public_id)
        if not run.file_key:
            raise NotFound(_("This pack run has no file yet."))
        with storage.open_object(run.file_key) as handle:
            data = handle.read()
        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = storage.content_disposition(
            run.file_name or "pack.pdf", download=request.query_params.get("inline") != "1"
        )
        return response


class PackRunPublishView(APIView):
    queryset = PackRun._base_manager.none()

    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="packs_run_publish", request=None, responses={200: dict})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .publishing import publish

        try:
            run = publish(_run(public_id), _user(request))
        except DjangoValidationError as error:
            return _conflict(error)
        return Response(run_body(_run(run.public_id)))


# ---- engagement templates ----------------------------------------------------------------------


def _templates() -> Any:
    from .templates import visible

    return visible(_org())


def _template(public_id: Any) -> EngagementTemplate:
    found: EngagementTemplate | None = _templates().filter(public_id=public_id).first()
    if found is None:
        raise NotFound(_("There's no such engagement template."))
    return found


def _check_practice(request: Request, template: EngagementTemplate | None = None) -> Any:
    acting = acting_practice()
    if acting is None:
        raise ValidationError(
            {
                "practice": [
                    serializers.ErrorDetail(
                        _("Work through your practice to edit its engagement templates."),
                        code="packs.template.no_practice",
                    )
                ]
            }
        )
    denied = api_error(
        errors.PERMISSION_DENIED, action=_("edit the practice's engagement templates")
    )
    if template is not None and template.practice_id != acting.pk:
        raise denied
    if not has_practice_perm(request.user, acting, PRACTICE_SETTINGS):
        raise denied
    return acting


def _sample_params(organisation: Organisation) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings
    from numo9.reports.parameters import resolve_range

    span = resolve_range("last_financial_year", timezone.localdate(), get_settings(organisation))
    return {"date_from": span.start, "date_to": span.end, "book": "accounting"}


class TemplateListView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="engagement_templates_list",
        parameters=[OpenApiParameter("type", str), OpenApiParameter("language", str)],
        responses={200: dict},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .template_models import EngagementType
        from .templates import resolve

        organisation = _org()
        rows = _templates()
        if request.query_params.get("type"):
            rows = rows.filter(type=request.query_params["type"])
        if request.query_params.get("language"):
            rows = rows.filter(language=request.query_params["language"])
        in_use = {
            found.pk
            for kind in EngagementType.values
            for language in ("en-ca", "fr-ca")
            if (found := resolve(organisation, kind, language)) is not None
        }
        return Response({"results": [template_body(t, in_use) for t in rows]})

    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="engagement_templates_new_draft",
        request=NewDraftSerializer,
        responses={201: dict},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .templates import new_draft

        practice = _check_practice(request)
        base = _template(_valid(NewDraftSerializer, request.data)["base"])
        if base.scope == TemplateScope.PRACTICE and base.practice_id != practice.pk:
            raise NotFound(_("There's no such engagement template."))
        draft = new_draft(base, practice, _user(request))
        return Response(template_body(_template(draft.public_id)), status=status.HTTP_201_CREATED)


class TemplatePlaceholdersView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="engagement_templates_placeholders", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        organisation = _org()
        values = values_for(organisation, _sample_params(organisation), {})
        return Response(
            {
                "placeholders": [
                    {"name": name, "label": str(label), "value": values.get(name, "")}
                    for name, label in PLACEHOLDERS.items()
                ]
            }
        )


class TemplateDetailView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="engagement_templates_get", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(template_body(_template(public_id)))

    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="engagement_templates_update",
        request=TemplateSerializer,
        responses={200: dict},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        from .templates import edit_draft

        item = _template(public_id)
        _check_practice(request, item)
        data = _valid(TemplateSerializer, request.data)
        try:
            edit_draft(item, name=data.get("name"), body=data.get("body"))
        except TemplateImmutable as error:
            return _conflict(error)
        return Response(template_body(_template(public_id)))

    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="engagement_templates_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _template(public_id)
        _check_practice(request, item)
        try:
            item.delete()
        except TemplateImmutable as error:
            return _conflict(error)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TemplatePublishView(APIView):
    @requires_permission(LAYOUTS_MANAGE.key)
    @requires_feature(FEATURE)
    @extend_schema(operation_id="engagement_templates_publish", request=None, responses={200: dict})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .templates import publish

        item = _template(public_id)
        _check_practice(request, item)
        try:
            with transaction.atomic():
                publish(item, _user(request))
        except TemplateInvalid as error:
            return Response(
                {
                    "code": error.error_list[0].code,
                    "detail": " ".join(error.messages),
                    "unknown": [u.as_dict() for u in scan(item.body).unknown],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except TemplateImmutable as error:
            return _conflict(error)
        return Response(template_body(_template(public_id)))


class TemplatePreviewView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="engagement_templates_preview",
        request=PreviewSerializer,
        responses={200: dict},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _template(public_id)
        data = _valid(PreviewSerializer, request.data)
        organisation = _org()
        text = data.get("body", item.body)
        values = values_for(organisation, _sample_params(organisation), {})
        return Response(render(text, values).as_dict())
