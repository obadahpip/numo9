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

Practice side, under ``/api/v1/practice/`` (not organisation-scoped: practice sweep), O-03-T07:

- ``GET  document-request-templates?practice=…`` — the practice's templates with their items (the
  four originals are seeded on first use, O-03-T04) and the builder's client list: organisations
  the user works on, each with ``has_owner`` (O-03-T09);
- ``GET  document-requests?practice=…`` — requests of the organisations the user may access
  (A-01): filters ``organisation``, ``engagement``, ``status`` (repeatable), ``outstanding=yes``
  (sent, not complete — the V-04 tile's drill-down, O-03-T13), ``scope=mine`` (the organisations
  the member is assigned to), ``q``; each with its progress;
- ``POST document-requests`` — create a draft (``organisation``, ``template``, ``items``
  [{label, label_fr, description, required, due_date}], ``title``, ``tax_year``, ``period``,
  ``due_date``, ``message``, ``engagement``; ``send: true`` sends it at once);
- ``GET / PATCH document-requests/<id>`` — the checklist with every file / change the title,
  message, dates, tax year, period and (draft only) the items in their new order;
- ``POST document-requests/<id>/send`` · ``…/cancel`` ``{reason}``;
- ``POST document-requests/<id>/items/<item>/review`` — ``{action: accept | reject | na | reopen,
  comment}``: practice staff with ``practice.requests.review`` only — an organisation's owner
  is not a practice member (404) and can never accept a file, nor can anyone accept a file they
  uploaded themselves (409 ``practice.request.own_upload``).

A refused item move answers **409** ``{detail, code, allowed}``; a missing reason 400.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.files.api import storage_errors
from numo9.files.models import Document
from numo9.files.services import check_name_and_size, store_received
from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.tenancy.context import current_org, practice_context
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    OrganisationRole,
    Practice,
    PracticeMember,
)

from . import docrequests
from .api_common import Conflict, Refused, data, is_member, parse_uuid, practice_for, require
from .models import (
    DocumentRequest,
    DocumentRequestItem,
    DocumentRequestItemStatus,
    DocumentRequestStatus,
    DocumentRequestTemplate,
    DocumentRequestTemplateItem,
    DocumentRequestUpload,
    Engagement,
)
from .permissions import REQUESTS_MANAGE, REQUESTS_REVIEW, REQUESTS_VIEW
from .request_templates import seed_templates
from .services_api import PRACTICE_PARAM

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


# ---- practice side (O-03-T07) -------------------------------------------------------------------

READ = "practice.requests.read"
WRITE = "practice.requests.write"
FEATURES = {"GET": READ, "POST": WRITE, "PATCH": WRITE}


def _engagements_module() -> Any:
    from . import engagements

    return engagements


def visible_requests(practice: Practice, user: Any) -> QuerySet[DocumentRequest]:
    """The practice's live requests of organisations the user may access."""
    served = _engagements_module().served_organisations(practice, user)
    return DocumentRequest.objects.for_practice(practice).filter(
        deleted_at__isnull=True, organisation__in=served.values("pk")
    )


def mine(practice: Practice, user: Any) -> set[int]:
    """The organisations the member is assigned to (directly or through groups): the dashboard's
    "my organisations" (V-04)."""
    from numo9.workspace.dashboard import member_organisations

    member = PracticeMember.objects.filter(practice=practice, user=user).first()
    return member_organisations(member) if member is not None else set()


def outstanding(rows: QuerySet[DocumentRequest]) -> QuerySet[DocumentRequest]:
    """Sent and not yet complete — what the V-04 tile counts (O-03-T13)."""
    return rows.filter(status=DocumentRequestStatus.SENT)


def filtered(request: Request, practice: Practice) -> QuerySet[DocumentRequest]:
    rows = visible_requests(practice, request.user)
    params = request.query_params
    if params.get("organisation"):
        rows = rows.filter(organisation__public_id=parse_uuid(params["organisation"]))
    if params.get("engagement"):
        rows = rows.filter(engagement__public_id=parse_uuid(params["engagement"]))
    wanted = [s for s in params.getlist("status") if s in DocumentRequestStatus.values]
    if wanted:
        rows = rows.filter(status__in=wanted)
    if params.get("outstanding") == "yes":
        rows = outstanding(rows)
    if params.get("scope") == "mine":
        rows = rows.filter(organisation_id__in=sorted(mine(practice, request.user)))
    query = " ".join((params.get("q") or "").split())
    if query:
        rows = rows.filter(
            Q(number__icontains=query)
            | Q(title__icontains=query)
            | Q(organisation__name__icontains=query)
        )
    return rows


def practice_request(request: Request, request_id: Any, permission: Any) -> DocumentRequest:
    """A request of the user's practice, of an organisation they may access; else 404."""
    row: DocumentRequest | None = (
        DocumentRequest._base_manager.filter(
            public_id=parse_uuid(request_id), deleted_at__isnull=True
        )
        .select_related("practice", "organisation")
        .first()
    )
    if row is None or not is_member(request.user, row.practice_id):
        raise NotFound
    if not _engagements_module().may_work_on(row.practice, request.user, row.organisation):
        raise NotFound
    require(request, row.practice, permission)
    return row


def template_payload(template: DocumentRequestTemplate) -> dict[str, Any]:
    rows = DocumentRequestTemplateItem._base_manager.filter(template=template).order_by(
        "position", "id"
    )
    return {
        "id": str(template.public_id),
        "name": template.name,
        "description": template.description,
        "seed_key": template.seed_key,
        "items": [
            {
                "label": r.label,
                "label_fr": r.label_fr,
                "description": r.description,
                "required": r.required,
                "due_offset_days": r.due_offset_days,
            }
            for r in rows
        ],
    }


class PracticeRequestCreateSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    organisation = serializers.UUIDField()
    template = serializers.UUIDField(required=False, allow_null=True)
    engagement = serializers.UUIDField(required=False, allow_null=True)
    items = serializers.ListField(child=serializers.DictField(), required=False, max_length=100)
    title = serializers.CharField(required=False, allow_blank=True, default="", max_length=200)
    message = serializers.CharField(required=False, allow_blank=True, default="", max_length=2000)
    tax_year = serializers.IntegerField(required=False, allow_null=True)
    period = serializers.CharField(required=False, allow_blank=True, default="", max_length=7)
    due_date = serializers.DateField(required=False, allow_null=True)
    send = serializers.BooleanField(required=False, default=False)


class PracticeRequestUpdateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(required=False, max_length=200)
    message = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    tax_year = serializers.IntegerField(required=False, allow_null=True)
    period = serializers.CharField(required=False, allow_blank=True, max_length=7)
    due_date = serializers.DateField(required=False, allow_null=True)
    items = serializers.ListField(child=serializers.DictField(), required=False, max_length=100)


class PracticeCancelSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(allow_blank=True)


class PracticeReviewSerializer(serializers.Serializer[Any]):
    action = serializers.ChoiceField(choices=["accept", "reject", "na", "reopen"])
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class PracticeRequestListSerializer(serializers.Serializer[Any]):
    count = serializers.IntegerField()
    counts = serializers.DictField()
    requests = serializers.ListField(child=serializers.DictField())


class PracticeTemplateListSerializer(serializers.Serializer[Any]):
    templates = serializers.ListField(child=serializers.DictField())
    organisations = serializers.ListField(child=serializers.DictField())


def _date(value: Any) -> dt.date | None:
    if value in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        raise Refused(_("Use a date like 2027-03-31."), "practice.request.date", "items") from None


def _items(values: list[dict[str, Any]]) -> list[docrequests.ItemInput]:
    """The builder's items: ``{label, label_fr, description, required, due_date}`` each."""
    return [
        docrequests.ItemInput(
            label=str(v.get("label") or "")[:200],
            label_fr=str(v.get("label_fr") or "")[:200],
            description=str(v.get("description") or "")[:500],
            required=v.get("required", True) not in (False, "false", 0, "0"),
            due_date=_date(v.get("due_date")),
        )
        for v in values
    ]


def practice_detail(row: DocumentRequest, user: Any) -> dict[str, Any]:
    body = present_request(row, items=True, language=language_of(user))
    body["engagement"] = (
        {"id": str(row.engagement.public_id), "number": row.engagement.number}
        if row.engagement_id and row.engagement
        else None
    )
    body["template"] = str(row.template.public_id) if row.template_id and row.template else None
    body["sent_by"] = _person(row.sent_by)
    body["owners"] = [_person(u) for u in docrequests.owners(row.organisation)]
    return body


def _send(row: DocumentRequest, user: Any) -> None:
    try:
        docrequests.send(row, user=user)
    except ValidationError as error:
        message, code, _field = (
            error.error_dict[next(iter(error.error_dict))][0].messages[0],
            error.error_dict[next(iter(error.error_dict))][0].code or "invalid",
            next(iter(error.error_dict)),
        )
        extra = {}
        if code == "practice.request.no_owner":
            extra["invite"] = f"/o/{row.organisation.public_id}/settings/users"
        raise Conflict(message, code, **extra) from None


class TemplateListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.requests.view (checked here)
    @checks_practice_permission(REQUESTS_VIEW.key)
    @extend_schema(
        operation_id="practice_request_templates_list",
        summary="The practice's document request templates (originals seeded on first use)",
        parameters=[PRACTICE_PARAM],
        responses=PracticeTemplateListSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, REQUESTS_VIEW)
        seed_templates(practice, language=language_of(request.user))
        rows = DocumentRequestTemplate.objects.for_practice(practice).filter(
            deleted_at__isnull=True, archived_at__isnull=True
        )
        # The builder's client picker (O-03-T09): organisations the user works on, and whether
        # each has an owner to answer (none → "invite the owner first").
        served = _engagements_module().served_organisations(practice, request.user)
        with_owner = set(
            OrganisationMember.objects.filter(
                organisation__in=served.values("pk"),
                role=OrganisationRole.OWNER,
                user__is_active=True,
            ).values_list("organisation_id", flat=True)
        )
        return Response(
            {
                "templates": [template_payload(t) for t in rows.order_by("name")],
                "organisations": [
                    {"id": str(o.public_id), "name": o.name, "has_owner": o.pk in with_owner}
                    for o in served.order_by("name")
                ],
            }
        )


class RequestListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.requests.view (checked here)
    @checks_practice_permission(REQUESTS_VIEW.key)
    @extend_schema(
        operation_id="practice_requests_list",
        summary="Document requests of the clients the user works on",
        parameters=[
            PRACTICE_PARAM,
            OpenApiParameter("organisation", str),
            OpenApiParameter("engagement", str),
            OpenApiParameter("status", str, many=True),
            OpenApiParameter("outstanding", str, enum=["yes"]),
            OpenApiParameter("scope", str, enum=["mine", "all"]),
            OpenApiParameter("q", str),
        ],
        responses=PracticeRequestListSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, REQUESTS_VIEW)
        rows = list(
            filtered(request, practice)
            .select_related("practice", "organisation")
            .order_by("due_date", "-created_at")
        )
        counts: dict[str, int] = dict.fromkeys(DocumentRequestStatus.values, 0)
        for row in rows:
            counts[row.status] += 1
        return Response(
            {"count": len(rows), "counts": counts, "requests": [present_request(r) for r in rows]}
        )

    @requires_permission(AUTHENTICATED)  # practice.requests.manage (checked here)
    @checks_practice_permission(REQUESTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_requests_create",
        summary="Create a document request (draft, or sent at once with send: true)",
        request=PracticeRequestCreateSerializer,
        responses={201: PortalRequestSerializer},
    )
    def post(self, request: Request) -> Response:
        practice = practice_for(request, REQUESTS_MANAGE)
        payload = PracticeRequestCreateSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        organisation = Organisation.objects.filter(public_id=values["organisation"]).first()
        engagements = _engagements_module()
        if organisation is None or not engagements.may_work_on(
            practice, request.user, organisation
        ):
            raise NotFound  # a client the user doesn't work on doesn't exist for them
        template = None
        if values.get("template"):
            template = (
                DocumentRequestTemplate.objects.for_practice(practice)
                .filter(public_id=values["template"], deleted_at__isnull=True)
                .first()
            )
            if template is None:
                raise Refused(
                    _("Choose one of the practice's templates."), "practice.template", "template"
                )
        engagement = None
        if values.get("engagement"):
            engagement = (
                Engagement.objects.for_practice(practice)
                .filter(public_id=values["engagement"], organisation=organisation)
                .first()
            )
            if engagement is None:
                raise Refused(
                    _("Choose an engagement of this organisation."),
                    "practice.request.engagement",
                    "engagement",
                )
        try:
            row = docrequests.create_request(
                practice,
                organisation,
                user=request.user,
                title=values.get("title", ""),
                template=template,
                items=_items(values["items"]) if "items" in values else None,
                engagement=engagement,
                tax_year=values.get("tax_year"),
                period=values.get("period", ""),
                due_date=values.get("due_date"),
                message=values.get("message", ""),
            )
        except ValidationError as error:
            raise refusal(error) from None
        if values.get("send"):
            _send(row, request.user)
            row.refresh_from_db()
        return Response(practice_detail(row, request.user), status=status.HTTP_201_CREATED)


class RequestDetailView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.requests.view (checked here)
    @checks_practice_permission(REQUESTS_VIEW.key)
    @extend_schema(
        operation_id="practice_requests_detail",
        summary="One document request: its checklist and every file sent",
        responses=PortalRequestSerializer,
    )
    def get(self, request: Request, request_id: uuid.UUID) -> Response:
        row = practice_request(request, request_id, REQUESTS_VIEW)
        return Response(practice_detail(row, request.user))

    @requires_permission(AUTHENTICATED)  # practice.requests.manage (checked here)
    @checks_practice_permission(REQUESTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_requests_update",
        summary="Change a request (items only while it is a draft)",
        request=PracticeRequestUpdateSerializer,
        responses=PortalRequestSerializer,
    )
    def patch(self, request: Request, request_id: uuid.UUID) -> Response:
        row = practice_request(request, request_id, REQUESTS_MANAGE)
        if row.status not in (DocumentRequestStatus.DRAFT, DocumentRequestStatus.SENT):
            raise Conflict(
                _("A completed or cancelled request can't change."), "practice.request.closed"
            )
        payload = PracticeRequestUpdateSerializer(data=data(request), partial=True)
        payload.is_valid(raise_exception=True)
        values = dict(payload.validated_data)
        items = values.pop("items", None)
        try:
            with transaction.atomic():
                for name, value in values.items():
                    setattr(row, name, value.strip() if isinstance(value, str) else value)
                with practice_context(row.practice):
                    row.full_clean(exclude=["practice", "created_by", "organisation", "number"])
                row.save()
                if items is not None:
                    docrequests.replace_items(row, _items(items), user=request.user)
        except ValidationError as error:
            raise refusal(error) from None
        return Response(practice_detail(row, request.user))


class RequestSendView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.requests.manage (checked here)
    @checks_practice_permission(REQUESTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_requests_send",
        summary="Send a draft request to the organisation's owners (409 without an owner)",
        request=None,
        responses=PortalRequestSerializer,
    )
    def post(self, request: Request, request_id: uuid.UUID) -> Response:
        row = practice_request(request, request_id, REQUESTS_MANAGE)
        _send(row, request.user)
        row.refresh_from_db()
        return Response(practice_detail(row, request.user))


class RequestCancelView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.requests.manage (checked here)
    @checks_practice_permission(REQUESTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_requests_cancel",
        summary="Cancel a request (reason required); its reminders stop",
        request=PracticeCancelSerializer,
        responses=PortalRequestSerializer,
    )
    def post(self, request: Request, request_id: uuid.UUID) -> Response:
        row = practice_request(request, request_id, REQUESTS_MANAGE)
        payload = PracticeCancelSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        try:
            docrequests.cancel(row, user=request.user, reason=payload.validated_data["reason"])
        except ValidationError as error:
            first = next(iter(error.error_dict.values()))[0]
            if first.code == "practice.request.closed":
                raise Conflict(first.messages[0], first.code) from None
            raise refusal(error) from None
        return Response(practice_detail(row, request.user))


class ItemReviewView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.requests.review (checked here)
    @checks_practice_permission(REQUESTS_REVIEW.key)
    @extend_schema(
        operation_id="practice_requests_review",
        summary="Accept, reject (comment), mark not applicable (reason) or reopen an item",
        request=PracticeReviewSerializer,
        responses=PortalRequestSerializer,
    )
    def post(self, request: Request, request_id: uuid.UUID, item_id: uuid.UUID) -> Response:
        row = practice_request(request, request_id, REQUESTS_REVIEW)
        item = portal_item(row, item_id)
        payload = PracticeReviewSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        action, comment = payload.validated_data["action"], payload.validated_data["comment"]
        try:
            if action == "accept":
                docrequests.accept(item, user=request.user)
            elif action == "reject":
                docrequests.reject(item, user=request.user, comment=comment)
            elif action == "na":
                docrequests.mark_not_applicable(item, user=request.user, reason=comment, staff=True)
            else:
                docrequests.reopen(item, user=request.user)
        except ValidationError as error:
            raise item_error(error) from None
        row.refresh_from_db()
        return Response(practice_detail(row, request.user))
