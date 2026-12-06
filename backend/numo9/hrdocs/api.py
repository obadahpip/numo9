"""HR documents API (M-05), under ``/api/v1/o/<org>/hr-documents/``.

- ``letters`` — ``GET`` the generated letters, newest first (``worker`` filter); ``POST``
  ``{worker, template, inputs, email}`` generates one (M-05-T05, ``numo9.hrdocs.generate``):
  201 with the letter, its PDF document and the worker attachment (the letter appears in the
  worker's Documents) and the email when ``email`` is true;
- ``letters/check`` — ``POST`` ``{worker, template, inputs}``: ``{ready, missing, filled,
  language, template, fallback}`` — on the variant the letter would use (the employee's
  language unless ``language`` is given; ``fallback`` when its French slot isn't written, M-05-T11)
  — every merge field without a value with its label, group and hint, before
  anything is generated (M-05-T06); a generate request with missing fields is a 400
  ``hrdocs.letter.missing_fields`` with the same ``missing`` list;
- ``letters/<id>`` — ``GET`` one letter;
- ``templates`` — ``GET`` (the five built-ins seeded on first read; ``archived=true``), ``POST``
  a template (a ``key`` of a built-in makes its other-language variant, M-05-T11);
- ``templates/<id>`` — ``GET``, ``PATCH``, ``DELETE`` (archive); ``templates/<id>/restore`` —
  ``POST`` un-archives, or gives a built-in its original text back (a new version);
- ``templates/preview`` — ``POST`` the live preview of a draft (M-05-T08);
- ``fields`` — ``GET`` the merge-field registry by group (the editor's picker).

Feature keys ``payroll.hr_documents.read`` / ``.write`` (402 naming Payroll without it);
permissions ``hr.documents.view`` / ``.edit`` (templates) / ``.generate`` (check, generate);
another organisation's records are a 404 (tenant sweep, ``tests/hrdocs_sweep_urls.py``).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.people.models import Worker
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .generate import LetterMissingFields, check_letter, generate_letter
from .merge import FIELDS, GROUP_LABELS, GROUPS, MergeContext, missing_fields, validate
from .models import GeneratedLetter, LetterTemplate, LetterType
from .pdf import letter_html, sample_context
from .permissions import DOCUMENTS_EDIT, DOCUMENTS_GENERATE, DOCUMENTS_VIEW
from .seed import ensure_builtin_templates, is_slot, restore_builtin

READ = "payroll.hr_documents.read"
WRITE = "payroll.hr_documents.write"


def one(model: Any, public_id: Any, field: str | None = None) -> Any:
    """The live row of the active organisation, else 404 (or a 400 on ``field``)."""
    try:
        found = model.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    except (DjangoValidationError, ValueError):
        found = None
    if found is None:
        if field is None:
            raise NotFound
        raise drf_errors(
            DjangoValidationError(
                {field: DjangoValidationError("There's no such record.", code="invalid")}
            )
        )
    return found


def letter_body(letter: GeneratedLetter) -> dict[str, Any]:
    document = letter.document
    return {
        "id": str(letter.public_id),
        "worker": {"id": str(letter.worker.public_id), "name": letter.worker.display_name},
        "template": {
            "id": str(letter.template.public_id),
            "name": letter.template.name,
            "key": letter.template.key,
        },
        "template_version": letter.template_version,
        "letter_type": letter.letter_type,
        "language": letter.language,
        "subject": letter.subject,
        "file_name": letter.file_name,
        "document": (
            {"id": str(document.public_id), "name": document.name, "status": document.status}
            if document is not None
            else None
        ),
        "inputs": letter.inputs,
        "emailed_to": letter.emailed_to,
        "email_message": str(letter.email_message) if letter.email_message else None,
        "created_at": letter.created_at,
        "created_by": getattr(letter.created_by, "name", "") if letter.created_by_id else "",
    }


class GenerateInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    template = serializers.UUIDField()
    language = serializers.ChoiceField(["en-ca", "fr-ca"], required=False)
    inputs = serializers.DictField(child=serializers.CharField(allow_blank=True), required=False)
    email = serializers.BooleanField(default=False)


class LetterListView(APIView):
    queryset = GeneratedLetter._base_manager.none()

    @requires_permission(DOCUMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="hrdocs_letters_list",
        parameters=[OpenApiParameter("worker", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = GeneratedLetter.objects.filter(deleted_at__isnull=True).select_related(
            "worker", "template", "document", "created_by"
        )
        if worker := request.query_params.get("worker"):
            rows = rows.filter(worker=one(Worker, worker, "worker"))
        return Response({"results": [letter_body(r) for r in rows[:500]]})

    @requires_permission(DOCUMENTS_GENERATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="hrdocs_letters_generate",
        request=GenerateInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = GenerateInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        worker = one(Worker, values["worker"], "worker")
        template = one(LetterTemplate, values["template"], "template")
        try:
            with transaction.atomic():
                made = generate_letter(
                    worker,
                    template,
                    inputs=values.get("inputs") or {},
                    email=values["email"],
                    user=request.user,
                    language=values.get("language"),
                )
        except LetterMissingFields as error:
            return Response(
                {
                    "code": error.code,
                    "detail": str(error.messages[0]),
                    "missing": missing_body(error.missing),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        body = letter_body(made.letter)
        body["attachment"] = {"id": str(made.attachment.public_id)}
        body["fallback"] = made.fallback
        return Response(body, status=status.HTTP_201_CREATED)


def missing_body(missing: Any) -> list[dict[str, Any]]:
    return [
        {
            "key": m.key,
            "label": m.label,
            "group": m.group,
            "group_label": m.group_label,
            "typed": m.typed,
            "hint": m.hint,
        }
        for m in missing
    ]


class CheckInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    template = serializers.UUIDField()
    language = serializers.ChoiceField(["en-ca", "fr-ca"], required=False)
    inputs = serializers.DictField(child=serializers.CharField(allow_blank=True), required=False)


class LetterCheckView(APIView):
    """M-05-T06: the missing-field check before generation (nothing is made or stored)."""

    queryset = GeneratedLetter._base_manager.none()

    @requires_permission(DOCUMENTS_GENERATE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="hrdocs_letters_check",
        request=CheckInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = CheckInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        worker = one(Worker, values["worker"], "worker")
        template = one(LetterTemplate, values["template"], "template")
        try:
            result = check_letter(
                worker,
                template,
                inputs=values.get("inputs") or {},
                user=request.user,
                language=values.get("language"),
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(
            {
                "ready": result.ready,
                "missing": missing_body(result.missing),
                "filled": result.filled,
                "language": result.language,
                "template": {"id": str(result.template.public_id), "name": result.template.name},
                "fallback": result.fallback,
            }
        )


class LetterDetailView(APIView):
    queryset = GeneratedLetter._base_manager.none()

    @requires_permission(DOCUMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="hrdocs_letter_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(letter_body(one(GeneratedLetter, public_id)))


# ---- templates, fields and preview (M-05-T08) ---------------------------------------------------


def template_body(row: LetterTemplate) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "key": row.key,
        "letter_type": row.letter_type,
        "language": row.language,
        "name": row.name,
        "subject": row.subject,
        "body": row.body,
        "version": row.version,
        "is_builtin": row.is_builtin,
        "i18n_key": row.i18n_key,
        "active": row.active,
        "archived": row.deleted_at is not None,
        "slot": is_slot(row),
        "updated_at": row.updated_at,
    }


class TemplateInput(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=120, required=False)
    letter_type = serializers.ChoiceField(LetterType.choices, required=False)
    language = serializers.CharField(max_length=5, required=False)
    subject = serializers.CharField(max_length=200, allow_blank=True, required=False)
    body = serializers.CharField(max_length=20_000, allow_blank=True, required=False)
    active = serializers.BooleanField(required=False)


def save_template(row: LetterTemplate) -> None:
    try:
        with transaction.atomic():
            row.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from error


class TemplateListView(APIView):
    queryset = LetterTemplate._base_manager.none()

    @requires_permission(DOCUMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="hrdocs_templates_list",
        parameters=[OpenApiParameter("archived", OpenApiTypes.BOOL)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        ensure_builtin_templates(current_org())
        archived = str(request.query_params.get("archived", "")).lower() in ("1", "true")
        rows = LetterTemplate.objects.all()
        if not archived:
            rows = rows.filter(deleted_at__isnull=True)
        return Response({"results": [template_body(r) for r in rows]})

    @requires_permission(DOCUMENTS_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="hrdocs_templates_create",
        request=TemplateInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = TemplateInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        key = str(request.data.get("key") or "") if isinstance(request.data, dict) else ""
        row = LetterTemplate(
            organisation=current_org(),
            key=key[:60],
            name=values.get("name", ""),
            letter_type=values.get("letter_type", LetterType.OTHER),
            language=values.get("language", "en-ca"),
            subject=values.get("subject", ""),
            body=values.get("body", ""),
            active=values.get("active", True),
        )
        user: Any = request.user
        row.created_by = user if getattr(user, "is_authenticated", False) else None
        source = (
            LetterTemplate.objects.filter(key=row.key, deleted_at__isnull=True).first()
            if row.key
            else None
        )
        if source is not None and source.is_builtin:
            # The French (or English) variant of a built-in shares its key and i18n key.
            row.i18n_key, row.letter_type = source.i18n_key, source.letter_type
        save_template(row)
        return Response(template_body(row), status=status.HTTP_201_CREATED)


class TemplateDetailView(APIView):
    queryset = LetterTemplate._base_manager.none()

    @requires_permission(DOCUMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="hrdocs_template_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(template_body(one(LetterTemplate, public_id)))

    @requires_permission(DOCUMENTS_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="hrdocs_template_update",
        request=TemplateInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        row = one(LetterTemplate, public_id)
        data = TemplateInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        for name, value in data.validated_data.items():
            if name == "language" and row.is_builtin:
                continue  # a built-in keeps its language; its other language is its own row
            setattr(row, name, value)
        save_template(row)
        return Response(template_body(row))

    @requires_permission(DOCUMENTS_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="hrdocs_template_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        """Archive (soft delete): letters already generated keep pointing at it."""
        one(LetterTemplate, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TemplateRestoreView(APIView):
    """``POST``: an archived template is restored; a live built-in gets its original text back
    (a new version)."""

    queryset = LetterTemplate._base_manager.none()

    @requires_permission(DOCUMENTS_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="hrdocs_template_restore", responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        try:
            row = LetterTemplate.objects.filter(public_id=public_id).first()
        except (DjangoValidationError, ValueError):
            row = None
        if row is None:
            raise NotFound
        if row.deleted_at is not None:
            taken = LetterTemplate.objects.filter(
                key=row.key, language=row.language, deleted_at__isnull=True
            ).exists()
            if taken:
                return Response(
                    {
                        "code": "hrdocs.template.name_taken",
                        "detail": str(
                            _("There is already a template called %(name)s in this language.")
                            % {"name": row.name}
                        ),
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            row.restore()
        elif row.is_builtin and row.language == "en-ca":
            restore_builtin(row)
        else:
            return Response(
                {
                    "code": "hrdocs.template.nothing_to_restore",
                    "detail": str(_("Only an archived template or a built-in can be restored.")),
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(template_body(row))


class FieldListView(APIView):
    """The merge-field registry by group, labels in the request's language (the picker)."""

    queryset = LetterTemplate._base_manager.none()

    @requires_permission(DOCUMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="hrdocs_fields_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response(
            {
                "groups": [
                    {
                        "key": group,
                        "label": str(GROUP_LABELS[group]),
                        "fields": [
                            {
                                "key": f.key,
                                "tag": f"{{{{ {f.key} }}}}",
                                "label": str(f.label),
                                "kind": f.kind,
                                "typed": f.typed,
                            }
                            for f in FIELDS
                            if f.group == group
                        ],
                    }
                    for group in GROUPS
                ]
            }
        )


class PreviewInput(serializers.Serializer[Any]):
    subject = serializers.CharField(max_length=200, allow_blank=True, required=False)
    body = serializers.CharField(max_length=20_000, allow_blank=True, required=False)
    language = serializers.ChoiceField(["en-ca", "fr-ca"], default="en-ca")
    name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    worker = serializers.UUIDField(required=False, allow_null=True)
    inputs = serializers.DictField(child=serializers.CharField(allow_blank=True), required=False)


class PreviewView(APIView):
    """M-05-T08: the live preview of an unsaved template — the letter's HTML (Letter page,
    0.75 in margins, branding) for the sample employee or a real one, with the tag problems
    (``validate``) and, for a real employee, the missing fields. Nothing is stored."""

    queryset = LetterTemplate._base_manager.none()

    @requires_permission(DOCUMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="hrdocs_templates_preview",
        request=PreviewInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = PreviewInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        draft = LetterTemplate(
            organisation=current_org(),
            name=values.get("name") or "",
            letter_type=LetterType.OTHER,
            language=values["language"],
            subject=values.get("subject", ""),
            body=values.get("body", ""),
        )
        problems = [
            {"tag": p.tag, "code": p.code, "message": p.message}
            for text in (draft.subject, draft.body)
            for p in validate(text)
        ]
        user = request.user if getattr(request.user, "is_authenticated", False) else None
        missing: list[dict[str, Any]] = []
        if values.get("worker"):
            worker = one(Worker, values["worker"], "worker")
            context = MergeContext(
                draft.organisation,
                worker,
                language=draft.language,
                inputs={k: v for k, v in (values.get("inputs") or {}).items() if v},
                user=user,
            )
            missing = missing_body(missing_fields((draft.subject, draft.body), context))
        else:
            context = sample_context(draft.organisation, draft.language, user)
        return Response(
            {"html": letter_html(draft, context), "problems": problems, "missing": missing}
        )
