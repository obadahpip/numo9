"""Public lead endpoint (Q-02-T03): ``POST /api/public/v1/leads/`` — anyone, no session.

The website's four forms (Contact, Book a guided demo, Accountant partnership, Newsletter) send
one JSON body:

- ``type`` — ``contact`` / ``demo`` / ``partner`` / ``newsletter``;
- the visitor: ``name``, ``email``, ``phone``, ``company``, ``province``, ``message``,
  ``client_count`` (partner), ``preferred_time`` / ``preferred_date`` (demo), ``locale``;
- required by type: every type needs ``email``; contact ``name`` + ``message``; demo ``name`` +
  ``company`` + ``province``; partner ``name`` + ``company`` (the firm) + ``province``;
  newsletter ``consent_newsletter: true`` (CASL express consent);
- consent: ``consent_marketing`` / ``consent_newsletter`` and ``consent_text_version`` (the
  wording version the page showed; must be a known version — ``consent.py``);
- first-touch source (Q-02-T06): ``utm_source`` … ``utm_content``, ``referral_code``,
  ``referrer``, ``landing_path``;
- spam protection (``spam.py``): ``website`` (honeypot, must stay empty) and ``captcha`` (the
  Turnstile / hCaptcha token, required when a verifier is configured).

Answers: **202** ``{"status": "received"}`` — also for a honeypot hit, so a bot can't tell (nothing
is stored); **400** field errors ``{field: [message]}`` with codes, or ``leads.captcha_failed``;
**429** ``leads.rate_limited`` with ``Retry-After`` (10 a minute per address by default).
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import Locale
from numo9.audit.context import client_ip
from numo9.catalogue.drf import CORE, requires_feature
from numo9.i18n.errors import api_error, error_detail
from numo9.orgsettings.validators import Province
from numo9.rbac.drf import PUBLIC, requires_permission

from . import consent, errors, services, spam
from .models import LeadType, PreferredTime

PHONE = re.compile(r"^[0-9+() .\-]{7,32}$")

#: Fields each type must have (``email`` is required for every type).
REQUIRED_BY_TYPE: dict[str, tuple[str, ...]] = {
    LeadType.CONTACT: ("name", "message"),
    LeadType.DEMO: ("name", "company", "province"),
    LeadType.PARTNER: ("name", "company", "province"),
    LeadType.NEWSLETTER: (),
}


def _text(max_length: int, **kwargs: Any) -> serializers.CharField:
    return serializers.CharField(
        max_length=max_length, required=False, allow_blank=True, default="", **kwargs
    )


class LeadSubmitSerializer(serializers.Serializer[Any]):
    type = serializers.ChoiceField(choices=LeadType.choices)
    name = _text(150)
    email = serializers.EmailField(max_length=254)
    phone = _text(32)
    company = _text(200)
    province = serializers.ChoiceField(
        choices=Province.choices, required=False, allow_blank=True, default=""
    )
    message = _text(5000, trim_whitespace=True)
    client_count = _text(16)
    preferred_time = serializers.ChoiceField(
        choices=PreferredTime.choices, required=False, allow_blank=True, default=""
    )
    preferred_date = serializers.DateField(required=False, allow_null=True, default=None)
    locale = serializers.ChoiceField(choices=Locale.choices, required=False, default="en-ca")
    utm_source = _text(100)
    utm_medium = _text(100)
    utm_campaign = _text(100)
    utm_term = _text(100)
    utm_content = _text(100)
    referral_code = _text(100)
    referrer = _text(500)
    landing_path = _text(300)
    consent_marketing = serializers.BooleanField(required=False, default=False)
    consent_newsletter = serializers.BooleanField(required=False, default=False)
    consent_text_version = _text(32)
    website = _text(500, help_text="Honeypot: hidden from people, must stay empty")
    captcha = _text(4096, help_text="Turnstile / hCaptcha token")

    def to_internal_value(self, data: Any) -> Any:
        if hasattr(data, "get") and isinstance(data.get("locale"), str):
            data = {**data, "locale": data["locale"].lower()}
        return super().to_internal_value(data)

    def validate_phone(self, value: str) -> str:
        if value and not PHONE.match(value):
            raise serializers.ValidationError(error_detail(errors.BAD_PHONE))
        return value

    def validate_preferred_date(self, value: dt.date | None) -> dt.date | None:
        if value is not None and value < timezone.localdate():
            raise serializers.ValidationError(error_detail(errors.DATE_IN_PAST))
        return value

    def validate_landing_path(self, value: str) -> str:
        if value and not value.startswith("/"):
            raise serializers.ValidationError(error_detail(errors.BAD_PATH))
        return value.split("?", 1)[0].split("#", 1)[0]

    def validate_referrer(self, value: str) -> str:
        return value.split("?", 1)[0].split("#", 1)[0]

    def validate_consent_text_version(self, value: str) -> str:
        if value and value not in consent.CONSENT_TEXTS:
            raise serializers.ValidationError(error_detail(errors.CONSENT_VERSION))
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        problems: dict[str, list[Any]] = {}
        for name in REQUIRED_BY_TYPE[attrs["type"]]:
            if not str(attrs.get(name) or "").strip():
                problems[name] = [error_detail(errors.REQUIRED)]
        if attrs["type"] == LeadType.NEWSLETTER and not attrs.get("consent_newsletter"):
            problems["consent_newsletter"] = [error_detail(errors.NEWSLETTER_CONSENT)]
        if attrs["type"] != LeadType.DEMO:  # demo-only fields are ignored elsewhere
            attrs["preferred_time"], attrs["preferred_date"] = "", None
        if problems:
            raise serializers.ValidationError(problems)
        return attrs


class LeadSubmitView(APIView):
    authentication_classes: list[type] = []  # anonymous website visitors; no session, no CSRF

    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website: no organisation, no product
    @extend_schema(
        operation_id="public_lead_submit",
        summary="Website: send a contact, demo, partner or newsletter enquiry",
        request=LeadSubmitSerializer,
        responses={
            202: inline_serializer("LeadReceived", {"status": serializers.CharField()}),
        },
        auth=[],
    )
    def post(self, request: Request) -> Response:
        address = client_ip(request)
        wait = spam.take(address)
        if wait:
            error = api_error(errors.RATE_LIMITED)
            response = Response(
                {"detail": error.detail, "code": errors.RATE_LIMITED.code, "retry_after": wait},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(wait)
            return response
        payload = LeadSubmitSerializer(data=request.data)
        honeypot = request.data.get("website") if hasattr(request.data, "get") else None
        if spam.is_bot(honeypot):  # same answer as a person gets; nothing stored
            return Response({"status": "received"}, status=status.HTTP_202_ACCEPTED)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        if not spam.captcha_ok(data.get("captcha"), address):
            raise api_error(errors.CAPTCHA_FAILED)
        services.submit(data)
        return Response({"status": "received"}, status=status.HTTP_202_ACCEPTED)
