"""Resumable upload sessions API (Y-02-T32), under ``/api/v1/documents/upload-sessions``.

The organisation is the active one of the ``X-Numo9-Org`` header (``TenantContextMiddleware``);
sessions are the signed-in person's own (another person's or another organisation's session id →
404). Permission ``files.upload`` and feature ``accounting.documents.write``, like the A-06 upload.

- ``POST upload-sessions`` ``{filename, content_type, size, sha256, idempotency_key}`` → 201 with
  the session (parts with presigned ``PUT`` URLs); the same idempotency key again → 200 with the
  same session (URLs renewed); > 25 MB → 413 ``files.too_large``; a type A-06 refuses → 415/400
  ``files.type_not_allowed``;
- ``GET upload-sessions/<id>`` → the session: which parts are done, fresh URLs for the others;
- ``POST upload-sessions/<id>/complete`` → the session completed with its ``document`` (in the
  documents inbox, status ``scanning``; ``duplicate`` when the organisation already had the file);
  idempotent; 409 ``files.upload_session.incomplete`` with ``missing_parts``.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.middleware import ORG_HEADER

from . import upload_sessions
from .api import WRITE, storage_errors
from .permissions import FILES_UPLOAD
from .upload_session_models import UploadSession

S = serializers

ORG_PARAMETER = OpenApiParameter(
    ORG_HEADER,
    str,
    location=OpenApiParameter.HEADER,
    required=True,
    description="Public id (UUID) of the active organisation.",
)


class UploadSessionRequest(S.Serializer[Any]):
    filename = S.CharField(max_length=255)
    content_type = S.CharField(max_length=100, allow_blank=True, default="")
    size = S.IntegerField(min_value=0)
    sha256 = S.RegexField(r"^[0-9a-fA-F]{64}$", help_text="Hex SHA-256 of the whole file.")
    idempotency_key = S.CharField(max_length=100, help_text="The client's job key (one per file).")


UploadSessionResponse = inline_serializer(
    name="UploadSession",
    fields={
        "id": S.UUIDField(),
        "status": S.ChoiceField(choices=["open", "completed", "failed", "expired"]),
        "filename": S.CharField(),
        "content_type": S.CharField(),
        "size": S.IntegerField(),
        "sha256": S.CharField(),
        "idempotency_key": S.CharField(),
        "part_size": S.IntegerField(),
        "part_count": S.IntegerField(),
        "parts": S.ListField(
            child=inline_serializer(
                name="UploadSessionPart",
                fields={
                    "number": S.IntegerField(),
                    "size": S.IntegerField(),
                    "done": S.BooleanField(),
                    "url": S.URLField(
                        allow_null=True, help_text="Presigned PUT URL; null once the part is done."
                    ),
                },
            )
        ),
        "parts_done": S.IntegerField(),
        "urls_expire_at": S.DateTimeField(allow_null=True),
        "expires_at": S.DateTimeField(),
        "max_size": S.IntegerField(),
        "error_code": S.CharField(allow_null=True),
        "document": inline_serializer(
            name="UploadSessionDocument",
            allow_null=True,
            fields={
                "id": S.UUIDField(),
                "name": S.CharField(),
                "status": S.CharField(),
                "duplicate": S.BooleanField(),
            },
        ),
    },
)


def _own(request: Request, public_id: Any) -> UploadSession:
    session: UploadSession | None = (
        UploadSession.objects.select_related("document", "result")
        .filter(public_id=public_id, uploaded_by=request.user, deleted_at__isnull=True)
        .first()
    )
    if session is None:
        raise NotFound
    return session


class UploadSessionListView(APIView):
    queryset = UploadSession._base_manager.none()

    @requires_permission(FILES_UPLOAD.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="upload_sessions_create",
        summary="Start (or resume, same idempotency key) a resumable upload of one file ≤ 25 MB",
        parameters=[ORG_PARAMETER],
        request=UploadSessionRequest,
        responses={201: UploadSessionResponse, 200: UploadSessionResponse},
    )
    def post(self, request: Request) -> Response:
        payload = UploadSessionRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        with storage_errors():
            session, created = upload_sessions.open_session(
                request.user,
                filename=data["filename"],
                content_type=data["content_type"],
                size=data["size"],
                sha256=data["sha256"],
                idempotency_key=data["idempotency_key"],
            )
            body = upload_sessions.describe(session)
        return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class UploadSessionDetailView(APIView):
    queryset = UploadSession._base_manager.none()

    @requires_permission(FILES_UPLOAD.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="upload_sessions_get",
        summary="An upload session: parts done and fresh URLs for the others (resume)",
        parameters=[ORG_PARAMETER],
        responses={200: UploadSessionResponse},
    )
    def get(self, request: Request, public_id: Any) -> Response:
        session = _own(request, public_id)
        with storage_errors():
            return Response(upload_sessions.describe(session))


class UploadSessionCompleteView(APIView):
    queryset = UploadSession._base_manager.none()

    @requires_permission(FILES_UPLOAD.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="upload_sessions_complete",
        summary="Finish the upload: the document in the inbox, virus scan, then E-05 reading",
        parameters=[ORG_PARAMETER],
        request=None,
        responses={200: UploadSessionResponse},
    )
    def post(self, request: Request, public_id: Any) -> Response:
        session = _own(request, public_id)
        with storage_errors():
            done = upload_sessions.complete(session)
            return Response(upload_sessions.describe(done))
