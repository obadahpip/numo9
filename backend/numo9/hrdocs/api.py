"""HR documents API (M-05), under ``/api/v1/o/<org>/hr-documents/``.

- ``letters`` — ``GET`` the generated letters, newest first (``worker`` filter); ``POST``
  ``{worker, template, inputs, email}`` generates one (M-05-T05, ``numo9.hrdocs.generate``):
  201 with the letter, its PDF document and the worker attachment (the letter appears in the
  worker's Documents) and the email when ``email`` is true;
- ``letters/check`` — ``POST`` ``{worker, template, inputs}``: ``{ready, missing, filled,
  language}`` — every merge field without a value with its label, group and hint, before
  anything is generated (M-05-T06); a generate request with missing fields is a 400
  ``hrdocs.letter.missing_fields`` with the same ``missing`` list;
- ``letters/<id>`` — ``GET`` one letter.

Feature keys ``payroll.hr_documents.read`` / ``.write`` (402 naming Payroll without it);
permissions ``hr.documents.view`` / ``hr.documents.generate``; another organisation's records are
a 404.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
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

from .generate import LetterMissingFields, check_letter, generate_letter
from .models import GeneratedLetter, LetterTemplate
from .permissions import DOCUMENTS_GENERATE, DOCUMENTS_VIEW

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
                worker, template, inputs=values.get("inputs") or {}, user=request.user
            )
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(
            {
                "ready": result.ready,
                "missing": missing_body(result.missing),
                "filled": result.filled,
                "language": result.language,
            }
        )


class LetterDetailView(APIView):
    queryset = GeneratedLetter._base_manager.none()

    @requires_permission(DOCUMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="hrdocs_letter_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(letter_body(one(GeneratedLetter, public_id)))
