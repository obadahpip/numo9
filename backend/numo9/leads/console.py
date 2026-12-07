"""Leads in the platform console (Q-02-T08), under ``/api/v1/platform/leads``.

Only holders of ``platform.leads.manage`` (Platform owner roles) — "leads visible only to Platform
Owner roles"; anyone else gets the permission refusal.

- ``GET  platform/leads`` — the leads, newest first, with filters (any of several values within
  one, all together): ``type``, ``status``, ``province`` (``none`` = without one), ``assigned``
  (a user id, ``me`` or ``none``), ``q`` (name, email or company contains, accents and case
  ignored), ``received_from`` / ``received_to`` (dates), paging ``page`` / ``page_size`` (1–200,
  default 50). Anonymised leads are listed without personal data.
- ``GET  platform/leads/export`` — the same filters, **every** matching row (all pages) as CSV in
  the list's order: the export equals the list.
- ``PATCH platform/leads/<id>`` — ``status`` and / or ``assigned_to`` (a platform user holding the
  permission, or null); audited ``leads.lead.updated`` with before / after.
- ``GET  platform/leads/assignees`` — the people a lead can be assigned to.

A bad filter value answers 400 ``platform.bad_filter`` naming the parameter.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import math
from typing import Any

from django.contrib.postgres.lookups import Unaccent
from django.db import transaction
from django.db.models import Q, QuerySet
from django.db.models.functions import Lower
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.catalogue.drf import CORE
from numo9.i18n import errors as i18n_errors
from numo9.i18n.errors import api_error, error_detail
from numo9.orgsettings.validators import Province
from numo9.rbac.drf import requires_permission

from . import errors
from .access import can_manage, managers
from .models import Lead, LeadStatus, LeadType
from .permissions import LEADS_MANAGE

MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50


class BadFilter(ValueError):
    def __init__(self, name: str, value: str) -> None:
        super().__init__(name)
        self.name, self.value = name, value


def _values(query: Any, name: str, allowed: list[str] | None = None) -> list[str]:
    values = [v.strip() for v in query.getlist(name) if v.strip()]
    for value in values:
        if allowed is not None and value not in allowed:
            raise BadFilter(name, value)
    return values


def _date(query: Any, name: str) -> dt.date | None:
    value = (query.get(name) or "").strip()
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise BadFilter(name, value) from None


def _int(query: Any, name: str, default: int, low: int, high: int) -> int:
    value = query.get(name)
    if value in (None, ""):
        return default
    try:
        number = int(value)
    except ValueError:
        raise BadFilter(name, str(value)) from None
    if not low <= number <= high:
        raise BadFilter(name, str(value))
    return number


def filtered(query: Any, user: Any) -> QuerySet[Lead]:
    """The leads matching the console filters, in the list's order (newest first)."""
    rows = Lead.objects.select_related("assigned_to").order_by("-created_at", "-id")
    if types := _values(query, "type", LeadType.values):
        rows = rows.filter(type__in=types)
    if statuses := _values(query, "status", LeadStatus.values):
        rows = rows.filter(status__in=statuses)
    if provinces := _values(query, "province", [*Province.values, "none"]):
        wanted = Q(province__in=[p for p in provinces if p != "none"])
        if "none" in provinces:
            wanted |= Q(province="")
        rows = rows.filter(wanted)
    if assigned := _values(query, "assigned"):
        wanted = Q(pk__in=[])
        for value in assigned:
            if value == "none":
                wanted |= Q(assigned_to__isnull=True)
            elif value == "me":
                wanted |= Q(assigned_to=user)
            else:
                wanted |= Q(assigned_to__public_id=value)
        rows = rows.filter(wanted)
    start, end = _date(query, "received_from"), _date(query, "received_to")
    if start:
        rows = rows.filter(created_at__date__gte=start)
    if end:
        rows = rows.filter(created_at__date__lte=end)
    q = (query.get("q") or "").strip()[:200]
    if q:
        from numo9.workspace.search import fold

        folded = fold(q)
        rows = rows.annotate(
            name_plain=Lower(Unaccent("name")),
            company_plain=Lower(Unaccent("company")),
        ).filter(
            Q(name_plain__contains=folded)
            | Q(company_plain__contains=folded)
            | Q(email__icontains=q)
        )
    return rows


def _uuid_ok(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def _check_assigned(query: Any) -> None:
    for value in _values(query, "assigned"):
        if value not in ("none", "me") and not _uuid_ok(value):
            raise BadFilter("assigned", value)


class LeadPersonSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id")
    name = serializers.CharField()
    email = serializers.CharField()


class LeadRowSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id")
    type = serializers.ChoiceField(choices=LeadType.choices)
    status = serializers.ChoiceField(choices=LeadStatus.choices)
    name = serializers.CharField()
    email = serializers.CharField()
    phone = serializers.CharField()
    company = serializers.CharField()
    province = serializers.CharField()
    message = serializers.CharField()
    client_count = serializers.CharField()
    preferred_time = serializers.CharField()
    preferred_date = serializers.DateField(allow_null=True)
    locale = serializers.CharField()
    source = serializers.CharField(  # type: ignore[assignment]  # a field named "source"
        help_text="google / cpc, ref: CODE or direct"
    )
    utm_source = serializers.CharField()
    utm_medium = serializers.CharField()
    utm_campaign = serializers.CharField()
    utm_term = serializers.CharField()
    utm_content = serializers.CharField()
    referral_code = serializers.CharField()
    referrer = serializers.CharField()
    landing_path = serializers.CharField()
    consent_marketing = serializers.BooleanField()
    consent_newsletter = serializers.BooleanField()
    consent_at = serializers.DateTimeField(allow_null=True)
    consent_text_version = serializers.CharField()
    assigned_to = LeadPersonSerializer(allow_null=True)
    anonymised = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()

    def get_anonymised(self, lead: Lead) -> bool:
        return lead.anonymised_at is not None


class LeadPageSerializer(serializers.Serializer[Any]):
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    pages = serializers.IntegerField()
    results = LeadRowSerializer(many=True)


class LeadUpdateSerializer(serializers.Serializer[Any]):
    status = serializers.ChoiceField(choices=LeadStatus.choices, required=False)
    assigned_to = serializers.UUIDField(
        required=False, allow_null=True, help_text="A platform user holding platform.leads.manage"
    )


FILTERS = [
    OpenApiParameter("type", OpenApiTypes.STR, many=True, enum=LeadType.values),
    OpenApiParameter("status", OpenApiTypes.STR, many=True, enum=LeadStatus.values),
    OpenApiParameter("province", OpenApiTypes.STR, many=True, description="Code or none"),
    OpenApiParameter("assigned", OpenApiTypes.STR, many=True, description="User id, me or none"),
    OpenApiParameter("q", OpenApiTypes.STR, description="Name, email or company contains"),
    OpenApiParameter("received_from", OpenApiTypes.DATE),
    OpenApiParameter("received_to", OpenApiTypes.DATE),
]


def _bad(bad: BadFilter) -> Exception:
    error = api_error(i18n_errors.PLATFORM_BAD_FILTER, name=bad.name, value=bad.value[:100])
    error.extra = {"field": bad.name}
    return error


def _rows(request: Request) -> QuerySet[Lead]:
    try:
        _check_assigned(request.query_params)
        return filtered(request.query_params, request.user)
    except BadFilter as bad:
        raise _bad(bad) from None


class PlatformLeadListView(APIView):
    required_feature = CORE

    @requires_permission(LEADS_MANAGE.key)
    @extend_schema(
        operation_id="platform_leads_list",
        summary="Website leads, newest first, with filters",
        parameters=[
            *FILTERS,
            OpenApiParameter("page", OpenApiTypes.INT),
            OpenApiParameter("page_size", OpenApiTypes.INT, description="1–200"),
        ],
        responses=LeadPageSerializer,
    )
    def get(self, request: Request) -> Response:
        rows = _rows(request)
        try:
            page = _int(request.query_params, "page", 1, 1, 1_000_000)
            size = _int(request.query_params, "page_size", DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)
        except BadFilter as bad:
            raise _bad(bad) from None
        count = rows.count()
        start = (page - 1) * size
        return Response(
            LeadPageSerializer(
                {
                    "count": count,
                    "page": page,
                    "page_size": size,
                    "pages": max(1, math.ceil(count / size)),
                    "results": list(rows[start : start + size]),
                }
            ).data
        )


EXPORT_COLUMNS = (
    "id",
    "received_at",
    "type",
    "status",
    "name",
    "email",
    "phone",
    "company",
    "province",
    "client_count",
    "preferred_time",
    "preferred_date",
    "message",
    "language",
    "source",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "referral_code",
    "referrer",
    "landing_path",
    "consent_marketing",
    "consent_newsletter",
    "consent_at",
    "consent_text_version",
    "assigned_to",
    "anonymised",
)

#: A cell starting with one of these is a formula in a spreadsheet: prefixed with ' (CSV injection).
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(_FORMULA) else text


def export_rows(rows: QuerySet[Lead]) -> list[list[str]]:
    out: list[list[str]] = []
    for lead in rows:
        values: list[Any] = [
            lead.public_id,
            lead.created_at.isoformat(),
            lead.type,
            lead.status,
            lead.name,
            lead.email,
            lead.phone,
            lead.company,
            lead.province,
            lead.client_count,
            lead.preferred_time,
            lead.preferred_date.isoformat() if lead.preferred_date else "",
            lead.message,
            lead.locale,
            lead.source,
            lead.utm_source,
            lead.utm_medium,
            lead.utm_campaign,
            lead.utm_term,
            lead.utm_content,
            lead.referral_code,
            lead.referrer,
            lead.landing_path,
            "yes" if lead.consent_marketing else "no",
            "yes" if lead.consent_newsletter else "no",
            lead.consent_at.isoformat() if lead.consent_at else "",
            lead.consent_text_version,
            lead.assigned_to.email if lead.assigned_to else "",
            "yes" if lead.anonymised_at else "no",
        ]
        out.append([_cell(v) for v in values])
    return out


def export_csv(rows: QuerySet[Lead]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(EXPORT_COLUMNS)
    writer.writerows(export_rows(rows))
    return buffer.getvalue()


class PlatformLeadExportView(APIView):
    required_feature = CORE

    @requires_permission(LEADS_MANAGE.key)
    @extend_schema(
        operation_id="platform_leads_export",
        summary="Website leads as CSV — every row the same filters list, in the list's order",
        parameters=FILTERS,
        responses={(200, "text/csv"): OpenApiTypes.STR},
    )
    def get(self, request: Request) -> HttpResponse:
        rows = _rows(request)
        from numo9.audit.service import record

        record(
            "leads.lead.exported",
            organisation=None,
            object_type="leads.Lead",
            meta={"rows": rows.count(), "filters": dict(request.query_params.lists())},
            actor=request.user,
        )
        response = HttpResponse(export_csv(rows), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="numo9-leads.csv"'
        return response


class PlatformLeadAssigneesView(APIView):
    required_feature = CORE

    @requires_permission(LEADS_MANAGE.key)
    @extend_schema(
        operation_id="platform_leads_assignees",
        summary="People a lead can be assigned to (platform users who manage leads)",
        responses=LeadPersonSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        return Response(LeadPersonSerializer(managers(), many=True).data)


def _person(user: User | None) -> str:
    return str(user.public_id) if user is not None else ""


class PlatformLeadDetailView(APIView):
    required_feature = CORE

    @requires_permission(LEADS_MANAGE.key)
    @extend_schema(
        operation_id="platform_lead_update",
        summary="Change a lead's status or assignee (audited)",
        request=LeadUpdateSerializer,
        responses=LeadRowSerializer,
    )
    def patch(self, request: Request, lead_id: Any) -> Response:
        payload = LeadUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        with transaction.atomic():
            lead = Lead.objects.select_for_update().filter(public_id=lead_id).first()
            if lead is None:
                raise NotFound(errors.LEAD_NOT_FOUND.text())
            before = {"status": lead.status, "assigned_to": _person(lead.assigned_to)}
            if "status" in data:
                lead.status = data["status"]
            if "assigned_to" in data:
                assignee = None
                if data["assigned_to"] is not None:
                    assignee = User.objects.filter(public_id=data["assigned_to"]).first()
                    if assignee is None or not can_manage(assignee):
                        raise serializers.ValidationError(
                            {"assigned_to": [error_detail(errors.BAD_ASSIGNEE)]}
                        )
                lead.assigned_to = assignee
            after = {"status": lead.status, "assigned_to": _person(lead.assigned_to)}
            if after != before:
                lead.save(update_fields=["status", "assigned_to", "updated_at"])
                from numo9.audit.service import record

                record(
                    "leads.lead.updated",
                    obj=lead,
                    organisation=None,
                    object_label=lead.get_type_display(),
                    changes={k: [before[k], after[k]] for k in after if before[k] != after[k]},
                    actor=request.user,
                )
        lead = Lead.objects.select_related("assigned_to").get(pk=lead.pk)
        return Response(LeadRowSerializer(lead).data)
