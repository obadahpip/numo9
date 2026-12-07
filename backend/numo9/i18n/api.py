"""The signed-in user's language and region (X-01-T11, X-01-T12, ADR-0021).

- ``GET   /api/v1/me`` → ``{email, name, locale, time_format}``;
- ``PATCH /api/v1/me`` with ``{locale?, time_format?}`` — the top-bar language switcher and
  Profile › Language and region. Only ``en-ca`` / ``fr-ca`` (any casing: ``fr-CA``) and
  ``12h`` / ``24h`` are accepted. The response sets the ``numo9_locale`` cookie (the web app's
  language) and is already in the new language; each change is audited
  (``accounts.user.language_changed``).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import translation
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import Locale, TimeFormat
from numo9.audit.service import record
from numo9.rbac.drf import AUTHENTICATED, requires_permission

from .middleware import sync_cookie


class MeSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(read_only=True)
    name = serializers.CharField(read_only=True)
    locale = serializers.ChoiceField(choices=Locale.choices, required=False)
    time_format = serializers.ChoiceField(choices=TimeFormat.choices, required=False)

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("locale"), str):
            # fr-CA / fr_CA → fr-ca; anything else stays as sent and the choice check refuses it.
            data = {**data, "locale": data["locale"].strip().replace("_", "-").lower()}
        return super().to_internal_value(data)


def _describe(user: Any) -> dict[str, Any]:
    return {
        "email": user.email,
        "name": user.name,
        "locale": user.locale,
        "time_format": user.time_format,
    }


class MeView(APIView):
    @requires_permission(AUTHENTICATED)  # the signed-in user's own profile only
    @extend_schema(operation_id="me_retrieve", summary="My profile", responses=MeSerializer)
    def get(self, request: Request) -> Response:
        return Response(MeSerializer(_describe(request.user)).data)

    @requires_permission(AUTHENTICATED)  # the signed-in user's own language and time format
    @extend_schema(
        operation_id="me_partial_update",
        summary="Change my language or time format",
        request=MeSerializer,
        responses=MeSerializer,
    )
    def patch(self, request: Request) -> Response:
        serializer = MeSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user: Any = request.user
        changes = {
            field: [getattr(user, field), value]
            for field, value in serializer.validated_data.items()
            if getattr(user, field) != value
        }
        if changes:
            with transaction.atomic():
                for field, (_old, new) in changes.items():
                    setattr(user, field, new)
                user.save(update_fields=list(changes))
                record(
                    "accounts.user.language_changed",
                    obj=user,
                    organisation=None,
                    changes=changes,
                    actor=user,
                )
        translation.activate(user.locale)
        request.locale = user.locale  # type: ignore[attr-defined]
        response = Response(MeSerializer(_describe(user)).data)
        response["Content-Language"] = user.locale
        sync_cookie(request._request, response, user.locale)
        return response
