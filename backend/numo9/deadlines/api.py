"""Deadline calendar API (O-04-T12), under ``/api/v1/practice/`` (not organisation-scoped:
practice sweep).

- ``GET practice/deadlines?practice=…&from=…&to=…`` — the deadlines due in the range (default:
  a week back to 60 days ahead; at most 400 days) of the organisations the user may access in the
  practice (A-01 resolver, re-read on **every** request: a revoked assignment removes its
  organisation's deadlines from the next answer), filters ``organisation``, ``group``, ``staff``
  (a member's user id or ``me``: the organisations that person serves), ``type`` and ``status``
  (repeatable), ``q``; each row with its status **now** (overdue as soon as ``due_at`` passed),
  the risk badge [E3], the actions' targets (Open return, Pay → G-09, Open engagement) and the
  counts by status. Engagement deadlines of another practice are not shown.
- ``POST practice/deadlines`` — a custom entry (``organisation``, ``title``, ``due_date``,
  ``note``; ``practice.deadlines.manage``);
- ``GET / PATCH / DELETE practice/deadlines/<id>`` — one deadline; only custom entries change
  (a derived one answers **409** ``deadlines.derived_read_only``).

A deadline of an organisation the user may not access, or of another practice's engagement,
answers 404.
"""

from __future__ import annotations

import datetime as dt
import uuid
import zoneinfo
from collections import Counter
from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.practice.api_common import Conflict, Refused, data, parse_uuid, practice_for, refused
from numo9.practice.engagements import served_organisations
from numo9.practice.services_api import PRACTICE_PARAM
from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.tenancy.models import DEFAULT_TIME_ZONE, Practice

from . import custom
from .models import DONE_STATUSES, PAYMENT_TYPES, Deadline, DeadlineStatus, DeadlineType
from .permissions import DEADLINES_MANAGE, DEADLINES_VIEW
from .risk import risk
from .status import DUE_SOON_DAYS, current

READ = "practice.deadlines.read"
WRITE = "practice.deadlines.write"
FEATURES = {"GET": READ, "POST": WRITE, "PATCH": WRITE, "DELETE": WRITE}
DEFAULT_BACK, DEFAULT_AHEAD, MAX_DAYS = 7, 60, 400
REASON = "practice deadline calendar: the organisations the A-01 resolver allows (one query)"

RETURN_TYPES = frozenset({DeadlineType.GST_HST_RETURN, DeadlineType.QST_RETURN})
SALES_TYPES = RETURN_TYPES | {DeadlineType.GST_HST_PAYMENT, DeadlineType.QST_PAYMENT}
CORPORATE_TYPES = frozenset(
    {DeadlineType.T2, DeadlineType.CORP_BALANCE_DUE, DeadlineType.CORP_INSTALMENT}
)
SLIP_TYPES = frozenset({DeadlineType.T4, DeadlineType.T4A, DeadlineType.T5, DeadlineType.RL1})


# ---- presentation -----------------------------------------------------------------------------


def links(row: Deadline) -> dict[str, str | None]:
    """The side panel's actions (only those that apply) and the source screen."""
    org = row.organisation.public_id
    details = row.details or {}
    open_return: str | None = None
    if row.type in SALES_TYPES:
        found = details.get("return")
        open_return = f"/o/{org}/tax/returns/{found}" if found else f"/o/{org}/tax/returns"
    elif row.type in CORPORATE_TYPES:
        open_return = f"/o/{org}/tax/corporate"
    elif row.type in SLIP_TYPES:
        open_return = f"/o/{org}/payroll/year-end"
    pay: str | None = None
    if row.type in PAYMENT_TYPES and row.status != DeadlineStatus.PAID:
        obligation = details.get("obligation")
        pay = f"/o/{org}/tax/payments" + (f"?obligation={obligation}" if obligation else "")
    engagement: str | None = None
    if row.type == DeadlineType.ENGAGEMENT and details.get("practice"):
        engagement = f"/p/{details['practice']}/engagements/{details.get('engagement')}"
    source = open_return or engagement
    if row.type == DeadlineType.PAYROLL_REMITTANCE:
        source = f"/o/{org}/payroll/remittances"
    return {
        "open_return": open_return,
        "pay": pay,
        "open_engagement": engagement,
        "source": source or pay,
    }


def local(row: Deadline) -> dt.datetime:
    """``due_at`` in the organisation's time zone (23:59:59 of the due date there)."""
    zone = zoneinfo.ZoneInfo(row.organisation.time_zone or DEFAULT_TIME_ZONE)
    return row.due_at.astimezone(zone)


def present(row: Deadline, now: dt.datetime) -> dict[str, Any]:
    details = row.details or {}
    rolled = details.get("rolled") or {}
    return {
        "id": str(row.public_id),
        "type": row.type,
        "type_label": str(DeadlineType(row.type).label),
        "label": row.label,
        "organisation": {
            "id": str(row.organisation.public_id),
            "name": row.organisation.name,
            "time_zone": row.organisation.time_zone,
        },
        "registration": row.registration_ref,
        "period_start": row.period_start.isoformat() if row.period_start else None,
        "period_end": row.period_end.isoformat() if row.period_end else None,
        "due_date": row.due_date.isoformat(),
        "due_at": local(row).isoformat(),
        "nominal_due_date": row.nominal_due_date.isoformat() if row.nominal_due_date else None,
        "rolled": bool(rolled.get("rolled")),
        "skipped": rolled.get("skipped") or [],
        "holidays_checked": details.get("holidays_checked", True) is not False,
        "status": current(row, now),
        "amount": f"{row.amount:.2f}" if row.amount is not None else None,
        "currency": "CAD",
        "derived": row.derived,
        "editable": row.editable,
        "note": row.note,
        "source_type": row.source_type,
        "risk": risk(row, now),
        "actions": links(row),
        "filed_at": row.filed_at.isoformat() if row.filed_at else None,
        "paid_at": row.paid_at.isoformat() if row.paid_at else None,
    }


# ---- scope and filters -------------------------------------------------------------------------


def scope(practice: Practice, user: Any) -> QuerySet[Deadline]:
    """Live deadlines of the organisations ``user`` may access in ``practice`` (A-01), without
    other practices' engagements."""
    served = served_organisations(practice, user).values("pk")
    return (
        Deadline.objects.unscoped(reason=REASON)
        .filter(organisation__in=served, deleted_at__isnull=True)
        .exclude(Q(type=DeadlineType.ENGAGEMENT) & ~Q(details__practice=str(practice.public_id)))
    )


def _date(value: str | None, field: str, default: dt.date) -> dt.date:
    if not value:
        return default
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise Refused(_("Use a date like 2027-03-31."), "deadlines.date", field) from None


def status_q(wanted: list[str], now: dt.datetime) -> Q:
    """The rows whose status **now** is one of ``wanted`` (time statuses from ``due_at``)."""
    soon = now + dt.timedelta(days=DUE_SOON_DAYS)
    open_ = ~Q(status__in=list(DONE_STATUSES))
    parts = {
        DeadlineStatus.FILED: Q(status=DeadlineStatus.FILED),
        DeadlineStatus.PAID: Q(status=DeadlineStatus.PAID),
        DeadlineStatus.OVERDUE: open_ & Q(due_at__lt=now),
        DeadlineStatus.DUE_SOON: open_ & Q(due_at__gte=now, due_at__lte=soon),
        DeadlineStatus.UPCOMING: open_ & Q(due_at__gt=soon),
    }
    found = Q(pk__in=[])
    for name in wanted:
        found |= parts[DeadlineStatus(name)]
    return found


def filtered(request: Request, practice: Practice, now: dt.datetime) -> tuple[Any, ...]:
    params = request.query_params
    today = timezone.localdate()
    start = _date(params.get("from"), "from", today - dt.timedelta(days=DEFAULT_BACK))
    end = _date(params.get("to"), "to", today + dt.timedelta(days=DEFAULT_AHEAD))
    if end < start:
        raise Refused(_("The range can't end before it starts."), "deadlines.range", "to")
    if (end - start).days > MAX_DAYS:
        raise Refused(
            _("Ask for at most %(days)s days at a time.") % {"days": MAX_DAYS},
            "deadlines.range",
            "to",
        )
    rows = scope(practice, request.user).filter(due_date__gte=start, due_date__lte=end)
    if params.get("organisation"):
        rows = rows.filter(organisation__public_id=parse_uuid(params["organisation"]))
    if params.get("group"):
        from numo9.workspace.models import OrgGroupMembership

        rows = rows.filter(
            organisation__in=OrgGroupMembership.objects.filter(
                group__practice=practice, group__public_id=parse_uuid(params["group"])
            ).values("organisation")
        )
    staff = params.get("staff")
    if staff:
        person: Any = (
            request.user
            if staff == "me"
            else User.objects.filter(
                public_id=parse_uuid(staff),
                practice_memberships__practice=practice,
            ).first()
        )
        if person is None:
            raise NotFound
        rows = rows.filter(organisation__in=served_organisations(practice, person).values("pk"))
    types = [t for t in params.getlist("type") if t in DeadlineType.values]
    if types:
        rows = rows.filter(type__in=types)
    wanted = [s for s in params.getlist("status") if s in DeadlineStatus.values]
    if wanted:
        rows = rows.filter(status_q(wanted, now))
    query = " ".join((params.get("q") or "").split())
    if query:
        rows = rows.filter(
            Q(label__icontains=query)
            | Q(organisation__name__icontains=query)
            | Q(registration_ref__icontains=query)
        )
    return rows, start, end


def _row(request: Request, deadline_id: Any, permission: Any) -> Deadline:
    practice = practice_for(request, permission)
    found = (
        scope(practice, request.user)
        .filter(public_id=parse_uuid(deadline_id))
        .select_related("organisation")
        .first()
    )
    if found is None:
        raise NotFound  # unknown, or a client the user doesn't work on: the same answer
    return found


# ---- serializers (OpenAPI) ---------------------------------------------------------------------


class DeadlineSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    type = serializers.ChoiceField(choices=DeadlineType.choices)
    type_label = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]  # the row's label (not Field.label)
    organisation = serializers.DictField()
    registration = serializers.CharField()
    period_start = serializers.DateField(allow_null=True)
    period_end = serializers.DateField(allow_null=True)
    due_date = serializers.DateField()
    due_at = serializers.DateTimeField()
    nominal_due_date = serializers.DateField(allow_null=True)
    rolled = serializers.BooleanField()
    skipped = serializers.ListField(child=serializers.DictField())
    holidays_checked = serializers.BooleanField()
    status = serializers.ChoiceField(choices=DeadlineStatus.choices)
    amount = serializers.CharField(allow_null=True)
    currency = serializers.CharField()
    derived = serializers.BooleanField()
    editable = serializers.BooleanField()
    note = serializers.CharField(allow_blank=True)
    source_type = serializers.CharField(allow_blank=True)
    risk = serializers.DictField()
    actions = serializers.DictField()
    filed_at = serializers.DateTimeField(allow_null=True)
    paid_at = serializers.DateTimeField(allow_null=True)


class DeadlineListSerializer(serializers.Serializer[Any]):
    as_of = serializers.DateTimeField()
    range = serializers.DictField()
    count = serializers.IntegerField()
    counts = serializers.DictField()
    deadlines = DeadlineSerializer(many=True)


class CustomCreateSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    organisation = serializers.UUIDField()
    title = serializers.CharField()
    due_date = serializers.CharField()
    note = serializers.CharField(required=False, allow_blank=True, default="")


class CustomUpdateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(required=False)
    due_date = serializers.CharField(required=False)
    note = serializers.CharField(required=False, allow_blank=True)


LIST_PARAMS = [
    PRACTICE_PARAM,
    OpenApiParameter("from", str),
    OpenApiParameter("to", str),
    OpenApiParameter("organisation", str),
    OpenApiParameter("group", str),
    OpenApiParameter("staff", str),
    OpenApiParameter("type", str, many=True),
    OpenApiParameter("status", str, many=True),
    OpenApiParameter("q", str),
]


# ---- views -------------------------------------------------------------------------------------


class DeadlineListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.deadlines.view (checked here)
    @checks_practice_permission(DEADLINES_VIEW.key)
    @extend_schema(
        operation_id="practice_deadlines_list",
        summary="Deadlines of the clients the user works on, in a date range",
        parameters=LIST_PARAMS,
        responses=DeadlineListSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, DEADLINES_VIEW)
        now = timezone.now()
        rows, start, end = filtered(request, practice, now)
        found = list(
            rows.select_related("organisation").order_by("due_date", "organisation__name", "type")
        )
        shown = [present(row, now) for row in found]
        counts = Counter(item["status"] for item in shown)
        return Response(
            {
                "as_of": now.isoformat(),
                "range": {"from": start.isoformat(), "to": end.isoformat()},
                "count": len(shown),
                "counts": {s: counts.get(s, 0) for s in DeadlineStatus.values},
                "deadlines": shown,
            }
        )

    @requires_permission(AUTHENTICATED)  # practice.deadlines.manage (checked here)
    @checks_practice_permission(DEADLINES_MANAGE.key)
    @extend_schema(
        operation_id="practice_deadlines_create",
        summary="Add a custom deadline entry",
        request=CustomCreateSerializer,
        responses={201: DeadlineSerializer},
    )
    def post(self, request: Request) -> Response:
        practice = practice_for(request, DEADLINES_MANAGE)
        payload = CustomCreateSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        organisation = (
            served_organisations(practice, request.user)
            .filter(public_id=values["organisation"])
            .first()
        )
        if organisation is None:
            raise Refused(
                _("Choose a client you work on."), "deadlines.organisation", "organisation"
            )
        with refused("title"):
            row = custom.add_custom(
                organisation,
                title=values["title"],
                due_date=values["due_date"],
                note=values.get("note") or "",
                user=request.user,
            )
        return Response(present(row, timezone.now()), status=status.HTTP_201_CREATED)


class DeadlineDetailView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.deadlines.view (checked here)
    @checks_practice_permission(DEADLINES_VIEW.key)
    @extend_schema(
        operation_id="practice_deadlines_detail",
        summary="One deadline",
        parameters=[PRACTICE_PARAM],
        responses=DeadlineSerializer,
    )
    def get(self, request: Request, deadline_id: uuid.UUID) -> Response:
        return Response(present(_row(request, deadline_id, DEADLINES_VIEW), timezone.now()))

    @requires_permission(AUTHENTICATED)  # practice.deadlines.manage (checked here)
    @checks_practice_permission(DEADLINES_MANAGE.key)
    @extend_schema(
        operation_id="practice_deadlines_update",
        summary="Change a custom deadline entry",
        parameters=[PRACTICE_PARAM],
        request=CustomUpdateSerializer,
        responses=DeadlineSerializer,
    )
    def patch(self, request: Request, deadline_id: uuid.UUID) -> Response:
        row = _row(request, deadline_id, DEADLINES_MANAGE)
        payload = CustomUpdateSerializer(data=data(request), partial=True)
        payload.is_valid(raise_exception=True)
        try:
            custom.update_custom(row, user=request.user, **payload.validated_data)
        except ValidationError as error:
            _raise(error)
        return Response(present(row, timezone.now()))

    @requires_permission(AUTHENTICATED)  # practice.deadlines.manage (checked here)
    @checks_practice_permission(DEADLINES_MANAGE.key)
    @extend_schema(
        operation_id="practice_deadlines_delete",
        summary="Delete a custom deadline entry",
        parameters=[PRACTICE_PARAM],
        responses={204: None},
    )
    def delete(self, request: Request, deadline_id: uuid.UUID) -> Response:
        row = _row(request, deadline_id, DEADLINES_MANAGE)
        try:
            custom.delete_custom(row, user=request.user)
        except ValidationError as error:
            _raise(error)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _raise(error: ValidationError) -> None:
    name, items = next(iter(error.error_dict.items()))
    code = items[0].code or "invalid"
    if code == "deadlines.derived_read_only":
        raise Conflict(items[0].messages[0], code)
    raise Refused(items[0].messages[0], code, name)
