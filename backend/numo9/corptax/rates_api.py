"""Corporate tax rates API (G-08-T17).

Platform console (``/api/v1/platform/tax/…``, ``platform.tax_rates.manage``):

- ``GET / POST platform/tax/corporate-rates`` — every rate row (jurisdiction, type, rate, limit,
  effective dates, source, note, confirmed) / add a row (``end_previous`` ends the open row the
  day before; overlaps refused 400);
- ``POST platform/tax/corporate-rates/<id>/confirm`` — the client confirmed the value;
- ``GET platform/tax/corporate-rate-proposals`` — proposals, pending first;
- ``POST platform/tax/corporate-rate-proposals/<id>/decide`` ``{accept, note}``.

Organisation (``/api/v1/o/<org>/tax/corporate/rates``, feature ``tax.corporate.*``):

- ``GET rates`` — the rate rows (read-only) and this organisation's proposals
  (``tax.corporate.view``);
- ``POST rates/proposals`` — propose an override (``tax.corporate.prepare``).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import org_context

from .api import READ, WRITE, current_org
from .models import (
    PROVINCES,
    CorporateTaxRate,
    CorptaxError,
    Jurisdiction,
    ProposalStatus,
    RateProposal,
    RateType,
)
from .permissions import CORPORATE_PREPARE, CORPORATE_VIEW, TAX_RATES_MANAGE
from .rates_admin import add_rate, confirm_rate, decide, propose


def rate_json(row: CorporateTaxRate) -> dict[str, Any]:
    return {
        "id": row.pk,
        "jurisdiction": row.jurisdiction,
        "jurisdiction_label": str(Jurisdiction(row.jurisdiction).label),
        "rate_type": row.rate_type,
        "rate_type_label": str(RateType(row.rate_type).label),
        "rate": f"{Decimal(row.rate).normalize():f}",
        "business_limit": None if row.business_limit is None else f"{row.business_limit:.2f}",
        "effective_from": row.effective_from,
        "effective_to": row.effective_to,
        "source": row.source,
        "note": row.note,
        "client_confirmed": row.client_confirmed,
    }


def proposal_json(row: RateProposal) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "organisation": row.organisation.name,
        "practice": row.practice.name if row.practice is not None else None,
        "jurisdiction": row.jurisdiction,
        "rate_type": row.rate_type,
        "rate": f"{Decimal(row.rate).normalize():f}",
        "business_limit": None if row.business_limit is None else f"{row.business_limit:.2f}",
        "effective_from": row.effective_from,
        "effective_to": row.effective_to,
        "note": row.note,
        "status": row.status,
        "status_label": str(ProposalStatus(row.status).label),
        "proposed_by": (row.created_by.name or row.created_by.email) if row.created_by else None,
        "created_at": row.created_at,
        "decided_at": row.decided_at,
        "decision_note": row.decision_note,
    }


def rates_list() -> list[dict[str, Any]]:
    return [rate_json(row) for row in CorporateTaxRate.objects.all()]


class RateSerializer(serializers.Serializer[Any]):
    jurisdiction = serializers.ChoiceField(choices=Jurisdiction.values)
    rate_type = serializers.ChoiceField(choices=RateType.values)
    rate = serializers.DecimalField(max_digits=7, decimal_places=4)
    business_limit = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )
    effective_from = serializers.DateField()
    effective_to = serializers.DateField(required=False, allow_null=True)
    source = serializers.CharField(max_length=500, required=False, allow_blank=True)  # type: ignore[assignment]
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    end_previous = serializers.BooleanField(default=True)


class DecideSerializer(serializers.Serializer[Any]):
    accept = serializers.BooleanField()
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


def refused(error: CorptaxError) -> ValidationError:
    return ValidationError(error.message_dict)


class PlatformRatesView(APIView):
    @requires_permission(TAX_RATES_MANAGE.key)
    @extend_schema(
        operation_id="platform_corporate_rates",
        summary="Every corporate tax rate row with its effective dates and source",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        pending = RateProposal._base_manager.filter(status=ProposalStatus.PENDING).count()
        return Response(
            {"rates": rates_list(), "provinces": list(PROVINCES), "pending_proposals": pending}
        )

    @requires_permission(TAX_RATES_MANAGE.key)
    @extend_schema(
        operation_id="platform_corporate_rate_add",
        summary="Add an effective-dated rate (ends the open row the day before)",
        request=RateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request) -> Response:
        incoming = RateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        end_previous = values.pop("end_previous")
        try:
            row = add_rate(values, user=request.user, end_previous=end_previous)
        except CorptaxError as error:
            raise refused(error) from error
        return Response(rate_json(row), status=status.HTTP_201_CREATED)


class PlatformRateConfirmView(APIView):
    @requires_permission(TAX_RATES_MANAGE.key)
    @extend_schema(
        operation_id="platform_corporate_rate_confirm",
        summary="Mark a seeded rate as confirmed by the client",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, pk: int) -> Response:
        row = CorporateTaxRate.objects.filter(pk=pk).first()
        if row is None:
            raise NotFound()
        return Response(rate_json(confirm_rate(row, user=request.user)))


class PlatformProposalsView(APIView):
    @requires_permission(TAX_RATES_MANAGE.key)
    @extend_schema(
        operation_id="platform_corporate_rate_proposals",
        summary="Rate override proposals, pending first",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        rows = RateProposal._base_manager.select_related(
            "organisation", "practice", "created_by"
        ).order_by("-status", "-created_at")[:200]
        ordered = sorted(rows, key=lambda r: (r.status != ProposalStatus.PENDING, -r.pk))
        return Response({"proposals": [proposal_json(row) for row in ordered]})


class PlatformProposalDecideView(APIView):
    @requires_permission(TAX_RATES_MANAGE.key)
    @extend_schema(
        operation_id="platform_corporate_rate_proposal_decide",
        summary="Accept (adds the rate) or reject (with a note) a rate proposal",
        request=DecideSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, public_id: Any) -> Response:
        row = (
            RateProposal._base_manager.select_related("organisation", "practice", "created_by")
            .filter(public_id=public_id)
            .first()
        )
        if row is None:
            raise NotFound()
        incoming = DecideSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        try:
            decide(row, accept=values["accept"], note=values.get("note", ""), user=request.user)
        except CorptaxError as error:
            raise refused(error) from error
        return Response(proposal_json(row))


class OrgRatesView(APIView):
    queryset = RateProposal._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_rates",
        summary="The corporate tax rates (read-only) and this organisation's override proposals",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        with org_context(organisation):
            proposals = list(
                RateProposal.objects.select_related("organisation", "practice", "created_by")
            )
        return Response(
            {
                "rates": rates_list(),
                "provinces": list(PROVINCES),
                "proposals": [proposal_json(row) for row in proposals],
            }
        )


class OrgProposalView(APIView):
    queryset = RateProposal._base_manager.none()

    @requires_permission(CORPORATE_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_corporate_rate_propose",
        summary="Propose a rate override to the platform owner",
        request=RateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        incoming = RateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        values.pop("end_previous", None)
        try:
            row = propose(organisation, values, user=request.user)
        except CorptaxError as error:
            raise refused(error) from error
        return Response(proposal_json(row), status=status.HTTP_201_CREATED)
