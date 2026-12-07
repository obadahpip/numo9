"""Pay-link settings API (D-08-T06) — feature ``accounting.online_payments``.

- ``GET / PUT o/<org>/payments/pay-link-setting`` ``{"include_pay_link": bool}`` — the
  organisation's default (``payments.gateway.view`` / ``payments.gateway.manage``);
- ``GET / PUT o/<org>/contacts/<id>/pay-link-setting`` ``{"include_pay_link": bool | null}`` — a
  contact's override, null = use the organisation's default (``contacts.contacts.view`` /
  ``contacts.contacts.manage``);
- ``GET / PUT o/<org>/invoices/<id>/pay-link-setting`` ``{"include_pay_link": bool | null}`` — one
  invoice's choice, null = as its contact (``sales.invoices.view`` / ``sales.invoices.send``).

Each answers ``{value, effective, source, inherited}`` (``preferences.pay_link_setting``).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.permissions import CONTACTS_MANAGE, CONTACTS_VIEW
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.sales.permissions import INVOICES_SEND, INVOICES_VIEW, INVOICES_WRITE
from numo9.tenancy.context import current_org

from .api import READ, WRITE
from .models import PaymentPreference
from .permissions import GATEWAY_MANAGE, GATEWAY_VIEW
from .preferences import (
    auto_collect_setting,
    pay_link_setting,
    retry_policy,
    set_auto_collect,
    set_pay_link,
    set_retry_policy,
)


class SettingSerializer(serializers.Serializer[Any]):
    include_pay_link = serializers.BooleanField(allow_null=True)


def _value(request: Request, *, nullable: bool) -> bool | None:
    payload = SettingSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    value: bool | None = payload.validated_data["include_pay_link"]
    if value is None and not nullable:
        raise serializers.ValidationError({"include_pay_link": [_("Choose on or off.")]})
    return value


def _contact(public_id: Any) -> Any:
    from numo9.contacts.models import Contact

    found = Contact.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise NotFound
    return found


def _invoice(public_id: Any) -> Any:
    from numo9.sales.models import Invoice

    found = Invoice.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise NotFound
    return found


class OrgPayLinkSettingView(APIView):
    queryset = PaymentPreference._base_manager.none()

    @requires_permission(GATEWAY_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_pay_link_setting",
        summary="Pay links: default",
        request=SettingSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(pay_link_setting(current_org()))

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_pay_link_setting_set",
        summary="Pay links: set default",
        request=SettingSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        value = _value(request, nullable=False)
        return Response(set_pay_link(current_org(), value, user=acting_user()))


def _contacts() -> Any:
    from numo9.contacts.models import Contact

    return Contact._base_manager.none()


class ContactPayLinkSettingView(APIView):
    queryset = _contacts()

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contact_pay_link_setting",
        summary="Pay links: a contact",
        request=SettingSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(pay_link_setting(current_org(), contact=_contact(public_id)))

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contact_pay_link_setting_set",
        summary="Pay links: set a contact",
        request=SettingSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _contact(public_id)
        value = _value(request, nullable=True)
        return Response(set_pay_link(current_org(), value, contact=found, user=acting_user()))


def _invoices() -> Any:
    from numo9.sales.models import Invoice

    return Invoice._base_manager.none()


class InvoicePayLinkSettingView(APIView):
    queryset = _invoices()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoice_pay_link_setting",
        summary="Pay links: an invoice",
        request=SettingSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(pay_link_setting(current_org(), invoice=_invoice(public_id)))

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoice_pay_link_setting_set",
        summary="Pay links: set an invoice",
        request=SettingSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _invoice(public_id)
        value = _value(request, nullable=True)
        return Response(set_pay_link(current_org(), value, invoice=found, user=acting_user()))


# ---- automatic collection (P-04-T06) -----------------------------------------------------------
# GET / PUT …/auto-collect-setting {"auto_collect": bool | null} at four levels: organisation
# (payments.gateway.view / manage; null refused), contact (contacts), recurring invoice
# (sales.invoices.view / write) and invoice (sales.invoices.view / send). Answers
# {value, effective, source, inherited} (preferences.auto_collect_setting; default off).


class AutoCollectSerializer(serializers.Serializer[Any]):
    auto_collect = serializers.BooleanField(allow_null=True)


class OrgAutoCollectSerializer(AutoCollectSerializer):
    """The organisation level also sets the retry policy (P-04-T08)."""

    retries = serializers.IntegerField(min_value=0, max_value=5, required=False)
    retry_days = serializers.IntegerField(min_value=1, max_value=30, required=False)


def _auto_value(request: Request, *, nullable: bool) -> bool | None:
    payload = AutoCollectSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    value: bool | None = payload.validated_data["auto_collect"]
    if value is None and not nullable:
        raise serializers.ValidationError({"auto_collect": [_("Choose on or off.")]})
    return value


def _template(public_id: Any) -> Any:
    from numo9.sales.models import RecurringInvoiceTemplate

    found = RecurringInvoiceTemplate.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


def _templates() -> Any:
    from numo9.sales.models import RecurringInvoiceTemplate

    return RecurringInvoiceTemplate._base_manager.none()


class OrgAutoCollectView(APIView):
    queryset = PaymentPreference._base_manager.none()

    @requires_permission(GATEWAY_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_auto_collect_setting",
        summary="Automatic collection: default",
        request=AutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        return Response({**auto_collect_setting(organisation), **retry_policy(organisation)})

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_auto_collect_setting_set",
        summary="Automatic collection: set default and the retry policy",
        request=OrgAutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        payload = OrgAutoCollectSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        if data["auto_collect"] is None:
            raise serializers.ValidationError({"auto_collect": [_("Choose on or off.")]})
        organisation = current_org()
        setting = set_auto_collect(organisation, data["auto_collect"], user=acting_user())
        if "retries" in data or "retry_days" in data:
            policy = retry_policy(organisation)
            set_retry_policy(
                organisation,
                data.get("retries", policy["retries"]),
                data.get("retry_days", policy["retry_days"]),
                user=acting_user(),
            )
        return Response({**setting, **retry_policy(organisation)})


class ContactAutoCollectView(APIView):
    queryset = _contacts()

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contact_auto_collect_setting",
        summary="Automatic collection: a contact",
        request=AutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(auto_collect_setting(current_org(), contact=_contact(public_id)))

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contact_auto_collect_setting_set",
        summary="Automatic collection: set a contact",
        request=AutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _contact(public_id)
        value = _auto_value(request, nullable=True)
        return Response(set_auto_collect(current_org(), value, contact=found, user=acting_user()))


class TemplateAutoCollectView(APIView):
    queryset = _templates()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="recurring_auto_collect_setting",
        summary="Automatic collection: a recurring invoice",
        request=AutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(auto_collect_setting(current_org(), template=_template(public_id)))

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="recurring_auto_collect_setting_set",
        summary="Automatic collection: set a recurring invoice",
        request=AutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _template(public_id)
        value = _auto_value(request, nullable=True)
        return Response(set_auto_collect(current_org(), value, template=found, user=acting_user()))


class InvoiceAutoCollectView(APIView):
    queryset = _invoices()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoice_auto_collect_setting",
        summary="Automatic collection: an invoice",
        request=AutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(auto_collect_setting(current_org(), invoice=_invoice(public_id)))

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoice_auto_collect_setting_set",
        summary="Automatic collection: set an invoice",
        request=AutoCollectSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _invoice(public_id)
        value = _auto_value(request, nullable=True)
        return Response(set_auto_collect(current_org(), value, invoice=found, user=acting_user()))
