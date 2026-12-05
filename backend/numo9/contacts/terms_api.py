"""Payment terms API (FN-04-T13, the B-01 terms master; wireframe FN-04.1) — the terms editor of
Settings › Payment terms:

- ``GET  /api/v1/o/<org>/payment-terms[?status=active|archived|all]`` — the organisation's terms
  in their order, each with its summary sentence in English and French
  (``terms_summary.summary``);
- ``POST /api/v1/o/<org>/payment-terms`` — add a term;
- ``GET / PATCH /api/v1/o/<org>/payment-terms/<id>`` — one term; PATCH changes the fields given
  (``status`` archives / restores it: terms are archived, never deleted).

Fields: ``name_i18n`` ({"en-ca", "fr-ca"}), ``terms_type``, ``days``, the E-07 discount
(``discount_pct``, ``discount_days``, ``discount_base``, ``discount_tax_adjust``) and the FN-04
late interest (``late_interest_pct``, ``late_interest_period``, ``late_interest_method``,
``late_interest_grace_days``, ``late_interest_minimum``). Validation is the model's
(``PaymentTerm.clean`` and the field checks): a refused term is a 400 ``{code, errors: {field:
[message]}}`` and nothing is saved. Changes are audited (``AuditedModel``).

Permissions ``contacts.contacts.view`` / ``.manage`` and feature ``accounting.contacts.read`` /
``.write`` — the terms master belongs to contacts (B-01), not to the Finance product: the late
interest fields are edited here too, and only charged once the Finance product runs them.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Max
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.models import TermsType
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org, org_context

from .api import READ, WRITE
from .models import (
    ContactStatus,
    DiscountBase,
    InterestMethod,
    InterestPeriod,
    PaymentTerm,
)
from .permissions import CONTACTS_MANAGE, CONTACTS_VIEW

FIELDS = (
    "name_i18n",
    "terms_type",
    "days",
    "discount_pct",
    "discount_days",
    "discount_base",
    "discount_tax_adjust",
    "late_interest_pct",
    "late_interest_period",
    "late_interest_method",
    "late_interest_grace_days",
    "late_interest_minimum",
    "status",
)


def term_json(term: PaymentTerm) -> dict[str, Any]:
    from .terms_summary import summary

    return {
        "id": str(term.public_id),
        "code": term.code,
        "name": term.name,
        "name_i18n": term.name_i18n or {},
        "terms_type": term.terms_type,
        "days": term.days,
        "discount_pct": f"{Decimal(term.discount_pct):.2f}",
        "discount_days": term.discount_days,
        "discount_base": term.discount_base,
        "discount_tax_adjust": term.discount_tax_adjust,
        "late_interest_pct": f"{Decimal(term.late_interest_pct):.3f}",
        "late_interest_period": term.late_interest_period,
        "late_interest_method": term.late_interest_method,
        "late_interest_grace_days": term.late_interest_grace_days,
        "late_interest_minimum": f"{Decimal(term.late_interest_minimum):.2f}",
        "late_interest_annual_pct": f"{term.late_interest_annual_pct.normalize():f}",
        "status": term.status,
        "summary": {"en-ca": summary(term, "en-ca"), "fr-ca": summary(term, "fr-ca")},
    }


class PaymentTermSerializer(serializers.Serializer[Any]):
    name_i18n = serializers.DictField(child=serializers.CharField(allow_blank=True))
    terms_type = serializers.ChoiceField(choices=TermsType.choices)
    days = serializers.IntegerField(min_value=0, max_value=32767)
    discount_pct = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal(0))
    discount_days = serializers.IntegerField(min_value=0, max_value=32767)
    discount_base = serializers.ChoiceField(choices=DiscountBase.choices)
    discount_tax_adjust = serializers.BooleanField()
    late_interest_pct = serializers.DecimalField(
        max_digits=6, decimal_places=3, min_value=Decimal(0)
    )
    late_interest_period = serializers.ChoiceField(choices=InterestPeriod.choices)
    late_interest_method = serializers.ChoiceField(choices=InterestMethod.choices)
    late_interest_grace_days = serializers.IntegerField(min_value=0, max_value=32767)
    late_interest_minimum = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal(0)
    )
    status = serializers.ChoiceField(choices=ContactStatus.choices)


def _refused(error: DjangoValidationError) -> Response:
    errors = {field: [str(m) for m in messages] for field, messages in error.message_dict.items()}
    return Response(
        {"code": "contacts.payment_term.invalid", "errors": errors},
        status=status.HTTP_400_BAD_REQUEST,
    )


def _save(term: PaymentTerm, data: dict[str, Any], user: Any) -> Response | None:
    for name, value in data.items():
        setattr(term, name, value)
    try:
        with transaction.atomic():
            term.save()
    except DjangoValidationError as error:
        return _refused(error)
    return None


class PaymentTermListView(APIView):
    queryset = PaymentTerm._base_manager.none()

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contacts_payment_terms",
        summary="The payment terms master with each term's summary sentence (en, fr)",
        parameters=[
            OpenApiParameter("status", OpenApiTypes.STR, enum=["active", "archived", "all"])
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        wanted = request.query_params.get("status", "active")
        if wanted not in ("active", "archived", "all"):
            raise ValidationError({"status": [_("Use active, archived or all.")]})
        with org_context(current_org()):
            rows = PaymentTerm.objects.filter(deleted_at__isnull=True)
            if wanted != "all":
                rows = rows.filter(status=wanted)
            return Response({"results": [term_json(t) for t in rows.order_by("position", "pk")]})

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contacts_payment_terms_create",
        summary="Add a payment term (validated like the master: window, ranges, unique name)",
        request=PaymentTermSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        given = PaymentTermSerializer(data=request.data, partial=True)
        given.is_valid(raise_exception=True)
        with org_context(organisation):
            top = PaymentTerm.objects.aggregate(top=Max("position"))["top"] or 0
            term = PaymentTerm(organisation=organisation, position=int(top) + 1)
            refused = _save(term, dict(given.validated_data), request.user)
            if refused is not None:
                return refused
            return Response(term_json(term), status=status.HTTP_201_CREATED)


class PaymentTermDetailView(APIView):
    queryset = PaymentTerm._base_manager.none()

    def _one(self, public_id: Any) -> PaymentTerm:
        found: PaymentTerm | None = PaymentTerm.objects.filter(
            public_id=public_id, deleted_at__isnull=True
        ).first()
        if found is None:
            raise NotFound
        return found

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contacts_payment_term",
        summary="One payment term with its summary sentence",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        with org_context(current_org()):
            return Response(term_json(self._one(public_id)))

    @requires_permission(CONTACTS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="contacts_payment_term_update",
        summary="Change a payment term (the fields given; status archives or restores it)",
        request=PaymentTermSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        given = PaymentTermSerializer(data=request.data, partial=True)
        given.is_valid(raise_exception=True)
        with org_context(current_org()):
            term = self._one(public_id)
            refused = _save(term, dict(given.validated_data), request.user)
            if refused is not None:
                return refused
            return Response(term_json(term))


__all__ = ["FIELDS", "PaymentTermDetailView", "PaymentTermListView", "term_json"]
