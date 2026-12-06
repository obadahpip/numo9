"""Journals, read only (W-01-T17, C-02): posted and reversed entries with their lines, by book."""

from __future__ import annotations

from typing import Any

from django.db.models import Prefetch, Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import Book, JournalEntry, JournalLine, JournalStatus
from numo9.rbac.drf import requires_permission

from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, money, one, page_of

READ, VIEW = "accounting.journals.read", "accounting.journals.view"
FILTERS = Filters(statuses={value: Q(status=value) for value in JournalStatus.values})


class JournalLineSerializer(serializers.Serializer[Any]):
    line_no = serializers.IntegerField()
    account_id = serializers.UUIDField()
    account_code = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    debit = serializers.CharField()
    credit = serializers.CharField()
    book = serializers.ChoiceField(choices=Book.choices)
    tax_code = serializers.CharField(allow_blank=True)
    contact_id = serializers.UUIDField(allow_null=True)
    tracking = serializers.DictField(child=serializers.CharField())


class JournalSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.IntegerField(allow_null=True)
    date = serializers.DateField()
    status = serializers.ChoiceField(choices=JournalStatus.choices)
    type = serializers.CharField()
    narration = serializers.CharField(allow_blank=True)
    source_type = serializers.CharField(allow_blank=True)
    source_id = serializers.CharField(allow_blank=True)
    reversal_of_id = serializers.UUIDField(allow_null=True)
    posted_at = serializers.DateTimeField(allow_null=True)
    lines = JournalLineSerializer(many=True)
    updated_at = serializers.DateTimeField()


def journal_body(entry: JournalEntry) -> dict[str, Any]:
    return {
        "id": str(entry.public_id),
        "number": entry.number,
        "date": entry.date.isoformat(),
        "status": entry.status,
        "type": entry.type,
        "narration": entry.narration,
        "source_type": entry.source_type,
        "source_id": entry.source_id,
        "reversal_of_id": str(entry.reversal_of.public_id) if entry.reversal_of else None,
        "posted_at": entry.posted_at.isoformat() if entry.posted_at else None,
        "lines": [
            {
                "line_no": line.line_no,
                "account_id": str(line.account.public_id),
                "account_code": line.account.code,
                "description": line.description,
                "debit": money(line.debit),
                "credit": money(line.credit),
                "book": line.book,
                "tax_code": line.tax_code,
                "contact_id": str(line.contact.public_id) if line.contact else None,
                "tracking": dict(line.tracking or {}),
            }
            for line in entry.lines.all()
        ],
        "updated_at": entry.updated_at.isoformat(),
    }


def _rows() -> QuerySet[JournalEntry]:
    lines = JournalLine.objects.select_related("account", "contact").order_by("line_no")
    return (
        JournalEntry.objects.filter(
            deleted_at__isnull=True,
            status__in=[JournalStatus.POSTED, JournalStatus.REVERSED],
        )
        .select_related("reversal_of")
        .prefetch_related(Prefetch("lines", queryset=lines))
    )


class JournalList(PublicAPIView):
    queryset = JournalEntry._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="journals_list",
        summary="Posted journals with their lines",
        parameters=[
            *list_parameters([JournalStatus.POSTED, JournalStatus.REVERSED]),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
        ],
        responses={200: page_of(JournalSerializer, "Journal")},
        tags=["Accounting"],
    )
    def get(self, request: Request) -> Response:
        rows = _rows()
        extra: dict[str, Any] = {}
        for name, lookup in (("date_from", "date__gte"), ("date_to", "date__lte")):
            value = request.query_params.get(name)
            if value:
                try:
                    import datetime as dt

                    day = dt.date.fromisoformat(value)
                except ValueError:
                    raise ValidationError({name: [_("Use the date format YYYY-MM-DD.")]}) from None
                rows = rows.filter(**{lookup: day})
                extra[name] = value
        return paginate(request, rows, journal_body, FILTERS, extra)


class JournalDetail(PublicAPIView):
    queryset = JournalEntry._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="journals_get",
        summary="One journal",
        responses={200: JournalSerializer},
        tags=["Accounting"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(journal_body(one(_rows(), public_id)))
