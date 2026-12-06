"""``GET /organisation`` — the credential's organisation (W-01-T12)."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import CORE, requires_feature
from numo9.orgsettings.models import TaxRegistration
from numo9.orgsettings.service import get_settings
from numo9.rbac.drf import requires_permission

from ..drf import requires_scope
from ..views import PublicAPIView


class RegistrationSerializer(serializers.Serializer[Any]):
    type = serializers.CharField()
    number = serializers.CharField()
    status = serializers.CharField()


class FiscalYearEnd(serializers.Serializer[Any]):
    month = serializers.IntegerField()
    day = serializers.IntegerField()


class OrganisationSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    legal_name = serializers.CharField()
    status = serializers.CharField()
    base_currency = serializers.CharField()
    time_zone = serializers.CharField()
    locale = serializers.CharField()
    province = serializers.CharField(allow_blank=True)
    country = serializers.CharField(allow_blank=True)
    fiscal_year_end = FiscalYearEnd()
    registrations = RegistrationSerializer(many=True)
    sandbox = serializers.BooleanField()


def organisation_body(organisation: Any) -> dict[str, Any]:
    from ..sandbox import is_sandbox

    settings = get_settings(organisation)
    registrations = TaxRegistration.objects.filter(deleted_at__isnull=True).order_by("pk")
    province = settings.physical_province or settings.mailing_province
    return {
        "id": str(organisation.public_id),
        "name": settings.display_name or organisation.name,
        "legal_name": settings.legal_name or organisation.name,
        "status": organisation.status,
        "base_currency": settings.base_currency,
        "time_zone": settings.time_zone or organisation.time_zone,
        "locale": organisation.locale,
        "province": province or "",
        "country": settings.physical_country or settings.mailing_country or "",
        "fiscal_year_end": {"month": settings.fye_month, "day": settings.fye_day},
        "registrations": [
            {"type": r.type, "number": r.number, "status": r.status} for r in registrations
        ],
        "sandbox": is_sandbox(organisation),
    }


class OrganisationView(PublicAPIView):
    @requires_permission("organisation.profile.view")
    @requires_feature(CORE)
    @requires_scope("accounting:read")
    @extend_schema(
        operation_id="organisation_get",
        summary="The organisation the credential belongs to",
        responses={200: OrganisationSerializer},
        tags=["Organisation"],
    )
    def get(self, request: Request) -> Response:
        return Response(organisation_body(self.require_principal().organisation))
