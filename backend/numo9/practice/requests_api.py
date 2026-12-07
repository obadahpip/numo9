"""Document requests API (O-03).

Organisation side — the client's checklist (portal; organisation-scoped, tenant sweep), O-03-T06:

- ``GET  o/<org>/document-requests`` — the organisation's sent and completed requests (drafts and
  cancelled ones never show), newest first, each with its progress;
- ``GET  o/<org>/document-requests/<id>`` — one request with its items (labels in the reader's
  language), their status, the accountant's comment and the files sent (every version);
- ``POST o/<org>/document-requests/<id>/items/<item>/upload`` — multipart ``file``: checked like
  every A-06 upload — ≤ 25 MB (413 ``files.too_large``), an accepted type whose content matches
  its name (415 ``files.type_not_allowed`` / ``files.type_mismatch``: an ``.exe``, or an
  executable named ``.pdf``) — stored in **this** organisation's documents inbox (never another:
  the request is looked up within the organisation of the URL), sent to the virus scan
  (``scanning``; the accountant can accept it only once it is clean) and tagged with the request's
  period and tax year. The same content the organisation already has (SHA-256) is not stored
  twice: the existing document is linked and the answer carries ``duplicate: true`` with a
  warning. A replacement keeps the earlier file as an older version.
- ``POST o/<org>/document-requests/<id>/items/<item>/not-applicable`` — ``{reason}``.

A refused item move answers **409** ``{detail, code, allowed}``; a missing reason 400.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.files.api import storage_errors
from numo9.files.models import Document
from numo9.files.services import check_name_and_size, store_received
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org
from numo9.tenancy.models import Organisation

from . import docrequests
from .api_common import Conflict, Refused, data
from .models import (
    DocumentRequest,
    DocumentRequestItem,
    DocumentRequestItemStatus,
    DocumentRequestStatus,
    DocumentRequestUpload,
)

PORTAL_READ = "portal.requests.read"
PORTAL_WRITE = "portal.requests.write"
VIEW = "documents.file.view"
UPLOAD = "documents.file.upload"


# ---- presentation (shared with the practice side) -------------------------------------------


def language_of(user: Any) -> str:
    return "fr-ca" if str(getattr(user, "locale", "")).lower().startswith("fr") else "en-ca"


def _person(user: Any) -> dict[str, Any] | None:
    if user is None:
        return None
    return {"id": str(user.public_id), "name": user.name or user.email}


def present_upload(upload: DocumentRequestUpload) -> dict[str, Any]:
    document = upload.document
    return {
        "id": str(upload.public_id),
        "version": upload.version,
        "current": upload.replaced_at is None,
        "duplicate": upload.duplicate,
        "uploaded_at": upload.created_at,
        "uploaded_by": _person(upload.uploaded_by),
        "document": {
            "id": str(document.public_id),
            "name": document.name,
            "size": document.size,
            "mime": document.mime,
            "status": document.status,
        },
    }


def present_item(
    item: DocumentRequestItem, language: str, uploads: list[DocumentRequestUpload]
) -> dict[str, Any]:
    return {
        "id": str(item.public_id),
        "position": item.position,
        "label": item.label_in(language),
        "label_en": item.label,
        "label_fr": item.label_fr,
        "description": item.description,
        "required": item.required,
        "due_date": item.due_date,
        "status": item.status,
        "status_label": str(DocumentRequestItemStatus(item.status).label),
        "na_reason": item.na_reason,
        "review_comment": item.review_comment,
        "reviewed_by": _person(item.reviewed_by),
        "reviewed_at": item.reviewed_at,
        "uploads": [present_upload(u) for u in uploads],
    }


def _uploads_by_item(items: list[DocumentRequestItem]) -> dict[int, list[DocumentRequestUpload]]:
    found: dict[int, list[DocumentRequestUpload]] = {i.pk: [] for i in items}
    rows = (
        DocumentRequestUpload._base_manager.filter(item__in=[i.pk for i in items])
        .select_related("document", "uploaded_by")
        .order_by("-version")
    )
    for row in rows:
        found[row.item_id].append(row)
    return found


def present_request(
    request: DocumentRequest, *, items: bool = False, language: str = "en-ca"
) -> dict[str, Any]:
    rows = docrequests.items_of(request)
    body: dict[str, Any] = {
        "id": str(request.public_id),
        "number": request.number,
        "title": request.title,
        "message": request.message,
        "status": request.status,
        "status_label": str(DocumentRequestStatus(request.status).label),
        "practice": {"id": str(request.practice.public_id), "name": request.practice.name},
        "organisation": {
            "id": str(request.organisation.public_id),
            "name": request.organisation.name,
        },
        "tax_year": request.tax_year,
        "period": request.period,
        "due_date": request.due_date,
        "sent_at": request.sent_at,
        "completed_at": request.completed_at,
        "cancelled_reason": request.cancelled_reason,
        "progress": docrequests.progress(request, rows),
    }
    if items:
        uploads = _uploads_by_item(rows)
        body["items"] = [present_item(i, language, uploads[i.pk]) for i in rows]
    return body


def conflict(error: ValidationError) -> Conflict:
    return Conflict(
        error.messages[0], error.code or "invalid", allowed=getattr(error, "allowed", [])
    )


def refusal(error: ValidationError) -> Refused:
    if hasattr(error, "error_dict"):
        name, found = next(iter(error.error_dict.items()))
        return Refused(found[0].messages[0], found[0].code or "invalid", name)
    return Refused(error.messages[0], error.code or "invalid", "non_field_errors")


def item_error(error: ValidationError) -> Exception:
    """A refused move → 409; a missing comment / reason (field-keyed) → 400."""
    if hasattr(error, "error_dict"):
        return refusal(error)
    return conflict(error)


# ---- organisation side ----------------------------------------------------------------------

VISIBLE = (DocumentRequestStatus.SENT, DocumentRequestStatus.COMPLETED)


def _organisation() -> Organisation:
    organisation = current_org()
    if organisation is None:  # pragma: no cover - RequiresPermission answers 404 first
        raise NotFound
    return organisation


def portal_request(request_id: Any) -> DocumentRequest:
    """A sent / completed request of the URL's organisation; anything else → 404."""
    row: DocumentRequest | None = (
        DocumentRequest._base_manager.filter(
            public_id=request_id,
            organisation=_organisation(),
            status__in=VISIBLE,
            deleted_at__isnull=True,
        )
        .select_related("practice", "organisation")
        .first()
    )
    if row is None:
        raise NotFound
    return row


def portal_item(request: DocumentRequest, item_id: Any) -> DocumentRequestItem:
    item: DocumentRequestItem | None = (
        DocumentRequestItem._base_manager.filter(public_id=item_id, request=request)
        .select_related("request")
        .first()
    )
    if item is None:
        raise NotFound
    return item


class PortalRequestListSerializer(serializers.Serializer[Any]):
    requests = serializers.ListField(child=serializers.DictField())


class PortalRequestSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.CharField()
    title = serializers.CharField()
    status = serializers.CharField()
    progress = serializers.DictField()
    items = serializers.ListField(child=serializers.DictField())


class PortalUploadSerializer(serializers.Serializer[Any]):
    file = serializers.FileField()


class PortalUploadResultSerializer(PortalRequestSerializer):
    duplicate = serializers.BooleanField()
    warning = serializers.CharField(allow_blank=True)


class PortalReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(allow_blank=True)


class OrganisationRequestListView(APIView):
    required_feature = {"GET": PORTAL_READ}

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="document_requests_portal_list",
        summary="The organisation's document requests from its accountant",
        responses=PortalRequestListSerializer,
    )
    def get(self, request: Request, org: uuid.UUID) -> Response:
        rows = (
            DocumentRequest._base_manager.filter(
                organisation=_organisation(), status__in=VISIBLE, deleted_at__isnull=True
            )
            .select_related("practice", "organisation")
            .order_by("-sent_at", "-pk")
        )
        return Response({"requests": [present_request(r) for r in rows]})


class OrganisationRequestDetailView(APIView):
    required_feature = {"GET": PORTAL_READ}

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="document_requests_portal_detail",
        summary="One document request with its checklist",
        responses=PortalRequestSerializer,
    )
    def get(self, request: Request, org: uuid.UUID, request_id: uuid.UUID) -> Response:
        row = portal_request(request_id)
        return Response(present_request(row, items=True, language=language_of(request.user)))


class OrganisationItemUploadView(APIView):
    required_feature = {"POST": PORTAL_WRITE}
    parser_classes = (MultiPartParser, FormParser)

    @requires_permission(UPLOAD)
    @extend_schema(
        operation_id="document_requests_portal_upload",
        summary="Upload (or replace) the file of a checklist item: ≤ 25 MB, type checked, "
        "virus-scanned, duplicate warned",
        request={"multipart/form-data": PortalUploadSerializer},
        responses={201: PortalUploadResultSerializer},
    )
    def post(
        self, request: Request, org: uuid.UUID, request_id: uuid.UUID, item_id: uuid.UUID
    ) -> Response:
        row = portal_request(request_id)
        item = portal_item(row, item_id)
        sent = request.FILES.get("file")
        if sent is None:
            raise Refused(_("Choose a file to upload."), "practice.request.file", "file")
        name = " ".join((sent.name or "").split())
        check_name_and_size(name, int(sent.size or 0))  # 413 / 415 before reading it
        try:
            docrequests._check_move(item, DocumentRequestItemStatus.UPLOADED, staff=False)
        except ValidationError as error:
            raise item_error(error) from None
        started = timezone.now()
        with storage_errors():
            document: Document = store_received(
                _organisation(), name, sent.read(), source="upload", sender=""
            )
        duplicate = document.created_at < started
        try:
            item, _upload, created = docrequests.upload_received(
                item, document, user=request.user, duplicate=duplicate
            )
        except ValidationError as error:
            raise item_error(error) from None
        warning = ""
        if duplicate or not created:
            warning = _(
                "You already sent this file (%(name)s): Numo9 kept one copy and linked it."
            ) % {"name": document.name}
        row.refresh_from_db()
        body = present_request(row, items=True, language=language_of(request.user))
        body["duplicate"] = bool(warning)
        body["warning"] = warning
        return Response(body, status=status.HTTP_201_CREATED)


class OrganisationItemNotApplicableView(APIView):
    required_feature = {"POST": PORTAL_WRITE}

    @requires_permission(UPLOAD)
    @extend_schema(
        operation_id="document_requests_portal_not_applicable",
        summary="Tell the accountant a checklist item doesn't apply (with a reason)",
        request=PortalReasonSerializer,
        responses=PortalRequestSerializer,
    )
    def post(
        self, request: Request, org: uuid.UUID, request_id: uuid.UUID, item_id: uuid.UUID
    ) -> Response:
        row = portal_request(request_id)
        item = portal_item(row, item_id)
        payload = PortalReasonSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        try:
            docrequests.mark_not_applicable(
                item, user=request.user, reason=payload.validated_data["reason"], staff=False
            )
        except ValidationError as error:
            raise item_error(error) from None
        row.refresh_from_db()
        return Response(present_request(row, items=True, language=language_of(request.user)))
