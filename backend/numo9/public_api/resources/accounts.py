"""``GET /accounts`` and ``GET /accounts/{id}`` — the chart of accounts (W-01-T12)."""

from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import Account, AccountStatus, AccountSubtype, AccountType
from numo9.rbac.drf import requires_permission

from ..drf import requires_scope
from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, one, page_of

READ = "accounting.chart_of_accounts.read"
VIEW = "accounting.accounts.view"
FILTERS = Filters(
    statuses={
        "active": Q(status=AccountStatus.ACTIVE),
        "archived": Q(status=AccountStatus.ARCHIVED),
    }
)


class AccountSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id")
    code = serializers.CharField()
    name = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    type = serializers.ChoiceField(choices=AccountType.choices)
    subtype = serializers.ChoiceField(choices=AccountSubtype.choices)
    parent_id = serializers.UUIDField(source="parent.public_id", allow_null=True, default=None)
    system_role = serializers.CharField(allow_blank=True)
    is_bank = serializers.BooleanField()
    gifi_code = serializers.CharField(source="gifi.code", allow_null=True, default=None)
    default_tax_code = serializers.CharField(source="default_tax_key", allow_blank=True)
    status = serializers.ChoiceField(choices=AccountStatus.choices)
    updated_at = serializers.DateTimeField()


def _rows() -> QuerySet[Account]:
    return Account.objects.filter(deleted_at__isnull=True).select_related("parent", "gifi")


class AccountList(PublicAPIView):
    queryset = Account._base_manager.none()  # public sweep: rows of Account

    @requires_permission(VIEW)
    @requires_feature(READ)
    @requires_scope("accounting:read")
    @extend_schema(
        operation_id="accounts_list",
        summary="The chart of accounts",
        parameters=[
            *list_parameters(["active", "archived"]),
            OpenApiParameter("type", str, enum=list(AccountType.values)),
        ],
        responses={200: page_of(AccountSerializer, "Account")},
        tags=["Accounting"],
    )
    def get(self, request: Request) -> Response:
        rows = _rows()
        kind = request.query_params.get("type")
        extra: dict[str, Any] = {}
        if kind:
            if kind not in AccountType.values:
                raise serializers.ValidationError({"type": [_("Unknown account type.")]})
            rows = rows.filter(type=kind)
            extra["type"] = kind
        return paginate(request, rows, lambda a: AccountSerializer(a).data, FILTERS, extra)


class AccountDetail(PublicAPIView):
    queryset = Account._base_manager.none()

    @requires_permission(VIEW)
    @requires_feature(READ)
    @requires_scope("accounting:read")
    @extend_schema(
        operation_id="accounts_get",
        summary="One account",
        responses={200: AccountSerializer},
        tags=["Accounting"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(AccountSerializer(one(_rows(), public_id)).data)
