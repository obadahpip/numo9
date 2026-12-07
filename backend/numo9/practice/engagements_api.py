"""Engagements API (O-02-T11).

Practice side, under ``/api/v1/practice/`` (not organisation-scoped: practice sweep):

- ``GET  engagements?practice=…`` — engagements of the organisations the user may access
  (A-01: admins all clients, staff their assigned ones): filters ``organisation``, ``group``,
  ``service``, ``status`` (repeatable), ``staff`` (owner's user id, ``me``), ``due_before``, ``q``;
  each with its lines total and the next manual moves (the board's allowed targets);
- ``POST engagements`` — create (``organisation``, ``lines`` [{service, quantity, unit_price,
  override_reason}], title, dates, ``owner`` user id, ``recurs``);
- ``GET / PATCH engagements/<id>`` — detail (lines, letters with their evidence, activity =
  transitions newest first) / change title, notes, dates, owner;
- ``POST engagements/<id>/transition`` — ``{to, reason, meta}``; a refusal is **409**
  ``{detail, code, allowed}``;
- ``POST engagements/<id>/send-for-signature`` — issue the letter (409 when not sendable);
- ``POST engagements/<id>/bill`` — the invoice in the practice's books (``practice.engagements.
  bill``; 409 when not completed or already billed; 400 without a billing organisation).

Organisation side (the portal's signature task, organisation-scoped — tenant sweep):

- ``GET  o/<org>/engagement-letters`` — letters waiting for the organisation's signature;
- ``POST o/<org>/engagement-letters/<id>/sign`` — ``{consent: true}`` by an Owner (403
  ``practice.signature.not_owner`` otherwise), evidence recorded with the request's IP and browser.

An engagement of an organisation the user may not access, or of another practice → 404.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, cast

from django.core.exceptions import ValidationError
from django.db.models import Prefetch, Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.tenancy.context import current_org
from numo9.tenancy.models import Organisation, Practice, PracticeMember

from . import billing, engagements, signature_flow, states
from .api_common import Conflict, Refused, data, is_member, parse_uuid, practice_for, require
from .events import deliverables_payload
from .models import (
    Engagement,
    EngagementLetter,
    EngagementLine,
    EngagementStatus,
    EngagementTransition,
    LetterStatus,
    Service,
)
from .permissions import ENGAGEMENTS_BILL, ENGAGEMENTS_MANAGE, ENGAGEMENTS_VIEW
from .services_api import PRACTICE_PARAM

READ = "practice.engagements.read"
WRITE = "practice.engagements.write"
FEATURES = {"GET": READ, "POST": WRITE, "PATCH": WRITE}


class PracticeEngagementSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.CharField()
    title = serializers.CharField()
    status = serializers.CharField()
    status_label = serializers.CharField()
    organisation = serializers.DictField()
    owner = serializers.DictField(allow_null=True)
    total = serializers.CharField()
    next = serializers.ListField(child=serializers.CharField())


class PracticeEngagementListSerializer(serializers.Serializer[Any]):
    count = serializers.IntegerField()
    counts = serializers.DictField()
    engagements = PracticeEngagementSerializer(many=True)


class PracticeEngagementDetailSerializer(PracticeEngagementSerializer):
    lines = serializers.ListField(child=serializers.DictField())
    letters = serializers.ListField(child=serializers.DictField())
    activity = serializers.ListField(child=serializers.DictField())


class PracticeEngagementLineInputSerializer(serializers.Serializer[Any]):
    service = serializers.UUIDField()
    quantity = serializers.CharField(required=False, default="1")
    unit_price = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    override_reason = serializers.CharField(required=False, allow_blank=True, default="")


class PracticeEngagementCreateSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    organisation = serializers.UUIDField()
    lines = PracticeEngagementLineInputSerializer(many=True)
    title = serializers.CharField(required=False, allow_blank=True, default="")
    engagement_date = serializers.DateField(required=False)
    period_start = serializers.DateField(required=False, allow_null=True)
    period_end = serializers.DateField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    owner = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    recurs = serializers.BooleanField(required=False, default=False)


class PracticeEngagementUpdateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    period_start = serializers.DateField(required=False, allow_null=True)
    period_end = serializers.DateField(required=False, allow_null=True)
    owner = serializers.UUIDField(required=False, allow_null=True)


class PracticeTransitionSerializer(serializers.Serializer[Any]):
    to = serializers.ChoiceField(choices=EngagementStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    meta = serializers.DictField(required=False, default=dict)


class PracticeSignSerializer(serializers.Serializer[Any]):
    consent = serializers.BooleanField()


# ---- presentation -------------------------------------------------------------------------------


def _person(member: PracticeMember | None) -> dict[str, Any] | None:
    if member is None:
        return None
    return {"id": str(member.user.public_id), "name": member.user.name or member.user.email}


def _billing_org_id(engagement: Engagement) -> str | None:
    from .settings import billing_organisation

    books = billing_organisation(engagement.practice)
    return str(books.public_id) if books else None


def _lines(engagement: Engagement) -> list[EngagementLine]:
    cache = getattr(engagement, "_prefetched_objects_cache", {})
    if "lines" in cache:
        return list(cache["lines"])
    return list(
        EngagementLine.objects.for_practice(engagement.practice_id).filter(engagement=engagement)
    )


def present(engagement: Engagement, totals: dict[int, Any] | None = None) -> dict[str, Any]:
    amount = (totals or {}).get(engagement.pk)
    if amount is None:
        amount = engagements.total(engagement)
    return {
        "id": engagement.public_id,
        "number": engagement.number,
        "title": engagement.title,
        "status": engagement.status,
        "status_label": states.label(engagement.status),
        "organisation": {
            "id": str(engagement.organisation.public_id),
            "name": engagement.organisation.name,
        },
        "owner": _person(engagement.owner_staff),
        "engagement_date": engagement.engagement_date,
        "period_start": engagement.period_start,
        "period_end": engagement.period_end,
        "due_date": engagement.due_date,
        "recurs": engagement.recurs,
        "cancelled_reason": engagement.cancelled_reason,
        "invoice": (
            {
                "id": str(engagement.invoice_id),
                "number": engagement.invoice_number,
                # The practice's billing organisation: the invoice and its credit note live there.
                "organisation": _billing_org_id(engagement),
            }
            if engagement.invoice_id
            else None
        ),
        "total": f"{amount:.2f}",
        "next": sorted(states.MANUAL.get(engagement.status, frozenset())),
        "services": [line.description for line in _lines(engagement)],
    }


def present_letter(letter: EngagementLetter) -> dict[str, Any]:
    return {
        "id": str(letter.public_id),
        "version": letter.version,
        "status": letter.status,
        "status_label": str(LetterStatus(letter.status).label),
        "language": letter.language,
        "text": letter.text,
        "sha256": letter.sha256,
        "document": str(letter.document.public_id) if letter.document else None,
        "sent_at": letter.sent_at,
        "withdrawn_at": letter.withdrawn_at,
        "signed_at": letter.signed_at,
        "signer": {"name": letter.signer_name, "email": letter.signer_email}
        if letter.signer_id
        else None,
        "signer_ip": letter.signer_ip,
        "signer_user_agent": letter.signer_user_agent,
        "consent_text": letter.consent_text,
        "certificate": str(letter.certificate.public_id) if letter.certificate else None,
        "certificate_sha256": letter.certificate_sha256,
    }


def detail(engagement: Engagement) -> dict[str, Any]:
    lines = EngagementLine.objects.for_practice(engagement.practice_id).filter(
        engagement=engagement
    )
    letters = EngagementLetter._base_manager.filter(engagement=engagement).select_related(
        "document", "certificate"
    )
    activity = EngagementTransition.objects.for_practice(engagement.practice_id).filter(
        engagement=engagement
    )
    return {
        **present(engagement),
        "notes": engagement.notes,
        "read_only": bool(getattr(engagement, "read_only", False)),
        "lines": [
            {
                "service": str(line.service.public_id),
                "description": line.description,
                "billing_type": line.billing_type,
                "unit_label": line.unit_label,
                "tax_code": line.tax_code,
                "quantity": f"{line.quantity:.2f}",
                "unit_price": f"{line.unit_price:.2f}",
                "catalogue_price": f"{line.catalogue_price:.2f}",
                "override_reason": line.override_reason,
                "amount": f"{line.amount:.2f}",
            }
            for line in lines.select_related("service")
        ],
        "letters": [present_letter(letter) for letter in letters],
        # The checklist items O-06 / O-03 turn into tasks and requests (O-02-T08 payload).
        "deliverables": deliverables_payload(engagement),
        "activity": [
            {
                "id": str(row.public_id),
                "at": row.created_at,
                "from": row.from_status,
                "from_label": states.label(row.from_status) if row.from_status else "",
                "to": row.to_status,
                "to_label": states.label(row.to_status),
                "by": row.actor_label,
                "reason": row.reason,
                "via": row.via,
            }
            for row in activity.order_by("-created_at", "-pk")
        ],
    }


# ---- helpers ------------------------------------------------------------------------------------


def _engagement(
    request: Request, engagement_id: Any, permission: Any, *, read: bool = False
) -> Engagement:
    """The engagement, for a member of its practice who may work on its client. ``read``: a staff
    member who lost the client (assignment removed mid-engagement) still reads the engagements they
    own or created — read-only (``read_only`` in the payload); everything else answers 404."""
    row: Engagement | None = (
        Engagement._base_manager.filter(
            public_id=parse_uuid(engagement_id), deleted_at__isnull=True
        )
        .select_related("practice", "organisation", "owner_staff__user")
        .first()
    )
    if row is None or not is_member(request.user, row.practice_id):
        raise NotFound  # another practice's
    if not engagements.may_work_on(row.practice, request.user, row.organisation):
        own = row.created_by_id == request.user.pk or (
            row.owner_staff is not None and row.owner_staff.user_id == request.user.pk
        )
        if not (read and own):
            raise NotFound  # a client the user doesn't work on
        row.read_only = True  # type: ignore[attr-defined]
    require(request, row.practice, permission)
    return row


def _member(practice: Practice, user_id: Any) -> PracticeMember | None:
    if user_id in (None, ""):
        return None
    found = PracticeMember.objects.filter(
        practice=practice, user__public_id=parse_uuid(user_id)
    ).first()
    if found is None:
        raise Refused(_("Choose a member of the practice."), "practice.engagement.owner", "owner")
    return found


def _conflict(error: ValidationError) -> Conflict:
    return Conflict(
        error.messages[0], error.code or "invalid", allowed=getattr(error, "allowed", [])
    )


def _refusal(error: ValidationError) -> Refused:
    if hasattr(error, "error_dict"):
        name, items = next(iter(error.error_dict.items()))
        return Refused(items[0].messages[0], items[0].code or "invalid", name)
    return Refused(error.messages[0], error.code or "invalid", "non_field_errors")


def _filtered(request: Request, practice: Practice) -> QuerySet[Engagement]:
    rows = engagements.visible_engagements(practice, request.user)
    params = request.query_params
    if params.get("organisation"):
        rows = rows.filter(organisation__public_id=parse_uuid(params["organisation"]))
    if params.get("group"):
        from numo9.workspace.models import OrgGroupMembership

        rows = rows.filter(
            organisation__in=OrgGroupMembership.objects.filter(
                group__practice=practice, group__public_id=parse_uuid(params["group"])
            ).values("organisation")
        )
    if params.get("service"):
        rows = rows.filter(lines__service__public_id=parse_uuid(params["service"]))
    wanted = [s for s in params.getlist("status") if s in EngagementStatus.values]
    if wanted:
        rows = rows.filter(status__in=wanted)
    staff = params.get("staff")
    if staff == "me":
        rows = rows.filter(owner_staff__user=cast(User, request.user))
    elif staff:
        rows = rows.filter(owner_staff__user__public_id=parse_uuid(staff))
    if params.get("due_before"):
        try:
            rows = rows.filter(due_date__lte=dt.date.fromisoformat(params["due_before"]))
        except ValueError:
            raise Refused(
                _("Use a date like 2027-03-31."), "practice.engagement.date", "due_before"
            ) from None
    query = " ".join((params.get("q") or "").split())
    if query:
        rows = rows.filter(
            Q(number__icontains=query)
            | Q(title__icontains=query)
            | Q(organisation__name__icontains=query)
        )
    return rows.distinct()


# ---- practice views -----------------------------------------------------------------------------


class EngagementListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.engagements.view (checked here)
    @checks_practice_permission(ENGAGEMENTS_VIEW.key)
    @extend_schema(
        operation_id="practice_engagements_list",
        summary="Engagements of the clients the user works on",
        parameters=[
            PRACTICE_PARAM,
            OpenApiParameter("organisation", str),
            OpenApiParameter("group", str),
            OpenApiParameter("service", str),
            OpenApiParameter("status", str, many=True),
            OpenApiParameter("staff", str),
            OpenApiParameter("due_before", str),
            OpenApiParameter("q", str),
        ],
        responses=PracticeEngagementListSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, ENGAGEMENTS_VIEW)
        rows = list(
            _filtered(request, practice)
            .select_related("organisation", "owner_staff__user")
            .prefetch_related(Prefetch("lines", queryset=EngagementLine._base_manager.all()))
            .order_by("due_date", "number")
        )
        counts: dict[str, int] = dict.fromkeys(EngagementStatus.values, 0)
        for row in rows:
            counts[row.status] += 1
        totals = {row.pk: sum((line.amount for line in row.lines.all()), start=0) for row in rows}
        return Response(
            {
                "count": len(rows),
                "counts": counts,
                "engagements": [present(row, totals) for row in rows],
            }
        )

    @requires_permission(AUTHENTICATED)  # practice.engagements.manage (checked here)
    @checks_practice_permission(ENGAGEMENTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_engagements_create",
        summary="Create an engagement",
        request=PracticeEngagementCreateSerializer,
        responses={201: PracticeEngagementDetailSerializer},
    )
    def post(self, request: Request) -> Response:
        practice = practice_for(request, ENGAGEMENTS_MANAGE)
        payload = PracticeEngagementCreateSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        organisation = Organisation.objects.filter(public_id=values["organisation"]).first()
        if organisation is None or not engagements.may_work_on(
            practice, request.user, organisation
        ):
            raise NotFound  # a client the user doesn't work on doesn't exist for them
        lines = []
        for item in values["lines"]:
            service = (
                Service.objects.for_practice(practice)
                .filter(public_id=item["service"], deleted_at__isnull=True)
                .first()
            )
            if service is None:
                raise Refused(
                    _("Choose one of the practice's services."), "practice.service", "lines"
                )
            lines.append(
                engagements.LineInput(
                    service,
                    item.get("quantity") or 1,
                    item.get("unit_price"),
                    item.get("override_reason") or "",
                )
            )
        try:
            created = engagements.create_engagement(
                practice,
                organisation,
                lines=lines,
                user=request.user,
                title=values.get("title", ""),
                engagement_date=values.get("engagement_date"),
                period_start=values.get("period_start"),
                period_end=values.get("period_end"),
                due_date=values.get("due_date"),
                owner_staff=_member(practice, values.get("owner")),
                notes=values.get("notes", ""),
                recurs=values.get("recurs", False),
            )
        except ValidationError as error:
            raise _refusal(error) from None
        return Response(detail(created), status=status.HTTP_201_CREATED)


class EngagementDetailView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.engagements.view (checked here)
    @checks_practice_permission(ENGAGEMENTS_VIEW.key)
    @extend_schema(
        operation_id="practice_engagements_detail",
        summary="One engagement: lines, letters, activity",
        responses=PracticeEngagementDetailSerializer,
    )
    def get(self, request: Request, engagement_id: uuid.UUID) -> Response:
        return Response(detail(_engagement(request, engagement_id, ENGAGEMENTS_VIEW, read=True)))

    @requires_permission(AUTHENTICATED)  # practice.engagements.manage (checked here)
    @checks_practice_permission(ENGAGEMENTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_engagements_update",
        summary="Change title, notes, dates, owner",
        request=PracticeEngagementUpdateSerializer,
        responses=PracticeEngagementDetailSerializer,
    )
    def patch(self, request: Request, engagement_id: uuid.UUID) -> Response:
        engagement = _engagement(request, engagement_id, ENGAGEMENTS_MANAGE)
        if engagement.status in (EngagementStatus.BILLED, EngagementStatus.CANCELLED):
            raise Conflict(
                _("A billed or cancelled engagement can't change."), "practice.engagement.locked"
            )
        payload = PracticeEngagementUpdateSerializer(data=data(request), partial=True)
        payload.is_valid(raise_exception=True)
        values = dict(payload.validated_data)
        if "owner" in values:
            engagement.owner_staff = _member(engagement.practice, values.pop("owner"))
        for name, value in values.items():
            setattr(engagement, name, value)
        if (
            engagement.period_start
            and engagement.period_end
            and engagement.period_end < engagement.period_start
        ):
            raise Refused(
                _("The period can't end before it starts."),
                "practice.engagement.period",
                "period_end",
            )
        engagement.save()
        return Response(detail(engagement))


class EngagementTransitionView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.engagements.manage (checked here)
    @checks_practice_permission(ENGAGEMENTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_engagements_transition",
        summary="Move an engagement to another status (409 with the reason when refused)",
        request=PracticeTransitionSerializer,
        responses=PracticeEngagementDetailSerializer,
    )
    def post(self, request: Request, engagement_id: uuid.UUID) -> Response:
        engagement = _engagement(request, engagement_id, ENGAGEMENTS_MANAGE)
        payload = PracticeTransitionSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        try:
            states.transition(
                engagement,
                values["to"],
                user=request.user,
                reason=values.get("reason", ""),
                meta=values.get("meta") or {},
            )
        except ValidationError as error:
            raise _conflict(error) from None
        return Response(detail(engagement))


class EngagementSendView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.engagements.manage (checked here)
    @checks_practice_permission(ENGAGEMENTS_MANAGE.key)
    @extend_schema(
        operation_id="practice_engagements_send_for_signature",
        summary="Issue the engagement letter and send it for signature",
        request=None,
        responses=PracticeEngagementDetailSerializer,
    )
    def post(self, request: Request, engagement_id: uuid.UUID) -> Response:
        engagement = _engagement(request, engagement_id, ENGAGEMENTS_MANAGE)
        try:
            signature_flow.send_for_signature(engagement, user=request.user)
        except ValidationError as error:
            raise _conflict(error) from None
        engagement.refresh_from_db()
        return Response(detail(engagement))


class EngagementBillView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.engagements.bill (checked here)
    @checks_practice_permission(ENGAGEMENTS_BILL.key)
    @extend_schema(
        operation_id="practice_engagements_bill",
        summary="Bill a completed engagement (one invoice in the practice's books)",
        request=None,
        responses=PracticeEngagementDetailSerializer,
    )
    def post(self, request: Request, engagement_id: uuid.UUID) -> Response:
        engagement = _engagement(request, engagement_id, ENGAGEMENTS_BILL)
        try:
            billing.bill(engagement, user=request.user)
        except ValidationError as error:
            if error.code == "practice.engagement.no_billing_org" or error.code == (
                "practice.engagement.no_revenue_account"
            ):
                raise _refusal(error) from None
            raise _conflict(error) from None
        engagement.refresh_from_db()
        return Response(detail(engagement))


# ---- organisation views (the portal's signature task) -------------------------------------------


class PortalLetterSerializer(serializers.Serializer[Any]):
    letters = serializers.ListField(child=serializers.DictField())


def _client_ip(request: Request) -> str | None:
    value = request.META.get("REMOTE_ADDR")
    return str(value) if value else None


class OrganisationLetterListView(APIView):
    required_feature = {"GET": "portal.requests.read"}

    @requires_permission("organisation.profile.view")
    @extend_schema(
        operation_id="engagement_letters_pending",
        summary="Engagement letters waiting for this organisation's signature",
        responses=PortalLetterSerializer,
    )
    def get(self, request: Request, org: uuid.UUID) -> Response:
        organisation = cast(Organisation, current_org())
        letters = signature_flow.pending_signatures(organisation)
        return Response(
            {
                "letters": [
                    {
                        **present_letter(letter),
                        "engagement": {
                            "number": letter.engagement.number,
                            "title": letter.engagement.title,
                            "practice": letter.engagement.practice.name,
                        },
                    }
                    for letter in letters
                ]
            }
        )


class OrganisationLetterSignView(APIView):
    required_feature = {"POST": "portal.requests.write"}

    @requires_permission("organisation.profile.view")  # the flow checks Owner itself
    @extend_schema(
        operation_id="engagement_letters_sign",
        summary="Sign an engagement letter (Owner; click-to-sign with evidence)",
        request=PracticeSignSerializer,
        responses=PortalLetterSerializer,
    )
    def post(self, request: Request, org: uuid.UUID, letter_id: uuid.UUID) -> Response:
        organisation = cast(Organisation, current_org())
        letter = (
            EngagementLetter._base_manager.filter(
                public_id=letter_id, engagement__organisation=organisation
            )
            .select_related("engagement")
            .first()
        )
        if letter is None:
            raise NotFound
        payload = PracticeSignSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        try:
            signature_flow.sign(
                letter,
                user=request.user,
                ip=_client_ip(request),
                user_agent=str(request.META.get("HTTP_USER_AGENT", "")),
                consent=payload.validated_data["consent"],
            )
        except ValidationError as error:
            if error.code == "practice.signature.not_owner":
                from rest_framework.exceptions import PermissionDenied

                raise PermissionDenied(detail=error.messages[0], code=error.code) from None
            if error.code == "practice.signature.consent":
                raise Refused(error.messages[0], error.code, "consent") from None
            raise _conflict(error) from None
        letter.refresh_from_db()
        return Response({"letters": [present_letter(letter)]})


# ---- saved views of the list (O-02-T13) ---------------------------------------------------------

VIEW_FILTERS = ("organisation", "group", "service", "status", "staff", "due_before", "q", "view")


class PracticeEngagementViewSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    filters = serializers.DictField()


class PracticeEngagementViewListSerializer(serializers.Serializer[Any]):
    views = PracticeEngagementViewSerializer(many=True)


class PracticeEngagementViewWriteSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=80)
    filters = serializers.DictField()


def _view_payload(view: Any) -> dict[str, Any]:
    return {"id": view.public_id, "name": view.name, "filters": view.filters}


class EngagementViewListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.engagements.view (checked here)
    @checks_practice_permission(ENGAGEMENTS_VIEW.key)
    @extend_schema(
        operation_id="practice_engagement_views_list",
        summary="The signed-in person's saved views of the engagements list",
        parameters=[PRACTICE_PARAM],
        responses=PracticeEngagementViewListSerializer,
    )
    def get(self, request: Request) -> Response:
        from .models import EngagementView

        practice = practice_for(request, ENGAGEMENTS_VIEW)
        views = EngagementView.objects.for_practice(practice).filter(user=cast(User, request.user))
        return Response({"views": [_view_payload(v) for v in views]})

    @requires_permission(AUTHENTICATED)  # practice.engagements.view (checked here)
    @checks_practice_permission(ENGAGEMENTS_VIEW.key)
    @extend_schema(
        operation_id="practice_engagement_views_save",
        summary="Save the list's filters under a name (same name: replaced)",
        request=PracticeEngagementViewWriteSerializer,
        responses={201: PracticeEngagementViewSerializer},
    )
    def post(self, request: Request) -> Response:
        from .models import EngagementView

        practice = practice_for(request, ENGAGEMENTS_VIEW)
        payload = PracticeEngagementViewWriteSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        name = " ".join(payload.validated_data["name"].split())
        if not name:
            raise Refused(_("Give the view a name."), "practice.engagement.view_name", "name")
        filters = {k: v for k, v in payload.validated_data["filters"].items() if k in VIEW_FILTERS}
        user = cast(User, request.user)
        view = (
            EngagementView.objects.for_practice(practice)
            .filter(user=user, name__iexact=name)
            .first()
        )
        if view is None:
            view = EngagementView(practice=practice, user=user, name=name)
        view.filters = filters
        view.save()
        return Response(_view_payload(view), status=status.HTTP_201_CREATED)


class EngagementViewDetailView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.engagements.view (checked here)
    @checks_practice_permission(ENGAGEMENTS_VIEW.key)
    @extend_schema(
        operation_id="practice_engagement_views_delete",
        summary="Delete one of your saved views",
        responses={204: None},
    )
    def delete(self, request: Request, view_id: uuid.UUID) -> Response:
        from .models import EngagementView

        view = EngagementView._base_manager.filter(
            public_id=view_id, user=cast(User, request.user)
        ).first()
        if view is None or not is_member(request.user, view.practice_id):
            raise NotFound  # someone else's view doesn't exist for you
        view.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
