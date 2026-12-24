"""The signed-in user's language and region (X-01-T11, X-01-T12) and the runtime fallback report
(X-01-T19), ADR-0021.

- ``GET   /api/v1/me`` → ``{email, name, locale, time_format}``;
- ``PATCH /api/v1/me`` with ``{locale?, time_format?}`` — the top-bar language switcher and
  Profile › Language and region. Only ``en-ca`` / ``fr-ca`` (any casing: ``fr-CA``) and
  ``12h`` / ``24h`` are accepted. The response sets the ``numo9_locale`` cookie (the web app's
  language) and is already in the new language; each change is audited
  (``accounts.user.language_changed``).
- ``POST /api/v1/i18n/missing-key`` with ``{key, route, locale}`` — the web app showed the English
  text of a message missing in French (never the raw key): one Sentry event
  ``missing_i18n_key`` per key and route per hour (rate-limited in the cache), 204 either way.
  Public (signed-out pages too), no session or CSRF; only well-formed keys, routes and locales are
  accepted.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.utils import translation
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import Locale, TimeFormat
from numo9.audit.service import record
from numo9.catalogue.drf import CORE
from numo9.rbac.drf import AUTHENTICATED, PUBLIC, RequiresPermission, requires_permission
from numo9.rbac.permissions import CATALOGUE_MANAGE, CONSOLE_VIEW

from .middleware import sync_cookie


class MeSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(read_only=True)
    name = serializers.CharField(read_only=True)
    locale = serializers.ChoiceField(choices=Locale.choices, required=False)
    time_format = serializers.ChoiceField(choices=TimeFormat.choices, required=False)
    #: Platform staff (any platform permission): the web app offers the console and lands
    #: them there when they have no organisation.
    platform = serializers.BooleanField(read_only=True)
    #: Whether the account must still set up two-factor authentication before anything else.
    two_factor_setup_required = serializers.BooleanField(read_only=True)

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
        "platform": _is_platform(user),
        "two_factor_setup_required": _two_factor_setup_required(user),
    }


def _is_platform(user: Any) -> bool:
    from numo9.rbac.resolver import platform_permissions

    return bool(platform_permissions(user))


def _two_factor_setup_required(user: Any) -> bool:
    from numo9.accounts.twofactor_policy import has_two_factor, two_factor_required

    # The accounts the 2FA policy binds (platform owners; practice admins when their practice
    # says so): every API call but the enrolment ones is refused until they enrol.
    return two_factor_required(user) is not None and not has_two_factor(user)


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


logger = logging.getLogger("numo9.i18n")

MESSAGE_ID = re.compile(r"^[a-z][a-zA-Z0-9]*(\.[a-zA-Z0-9]+){1,8}$")
ROUTE = re.compile(r"^/[\w\-./\[\]]{0,199}$")
#: One event per key and route in this window (seconds).
REPORT_WINDOW = 3600
#: At most this many distinct events per window across all keys (a broken release can't flood).
REPORT_BUDGET = 200


class MissingKeySerializer(serializers.Serializer[Any]):
    key = serializers.RegexField(MESSAGE_ID, max_length=200)
    route = serializers.RegexField(ROUTE, max_length=200)
    locale = serializers.ChoiceField(choices=["fr-CA", "en-CA"])


def _route_pattern(route: str) -> str:
    """``/o/3f2a…/sales/invoices/42`` → ``/o/:id/sales/invoices/:id`` (one event per screen)."""
    parts = [
        ":id" if re.fullmatch(r"[0-9a-f-]{8,}|\d+", part) else part for part in route.split("/")
    ]
    return "/".join(parts)


def report_missing_key(key: str, route: str, locale: str) -> bool:
    """Send ``missing_i18n_key`` to Sentry unless this key and route was reported in the last
    hour or the hourly budget is spent. Returns whether an event was sent."""
    route = _route_pattern(route)
    marker = f"i18n:missing:{locale}:{key}:{route}"
    if not cache.add(marker, 1, REPORT_WINDOW):
        return False
    cache.add("i18n:missing:budget", 0, REPORT_WINDOW)
    try:
        spent = cache.incr("i18n:missing:budget")
    except ValueError:
        spent = 1
    if spent > REPORT_BUDGET:
        return False
    import sentry_sdk

    with sentry_sdk.new_scope() as scope:
        scope.set_tag("i18n.key", key)
        scope.set_tag("i18n.route", route)
        scope.set_tag("i18n.locale", locale)
        scope.fingerprint = ["missing_i18n_key", key]
        sentry_sdk.capture_message("missing_i18n_key", level="warning")
    logger.warning("missing_i18n_key", extra={"key": key, "route": route, "locale": locale})
    return True


class MissingKeyView(APIView):
    permission_classes = [RequiresPermission, AllowAny]
    authentication_classes: list[Any] = []  # no session, no CSRF: a beacon from any page

    @requires_permission(PUBLIC)  # a report about the app's own catalogue, no data
    @extend_schema(
        operation_id="i18n_missing_key",
        summary="Report a message shown in English because the French is missing",
        request=MissingKeySerializer,
        responses={204: None},
    )
    def post(self, request: Request) -> Response:
        serializer = MissingKeySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report_missing_key(**serializer.validated_data)
        except Exception:  # noqa: BLE001 — a beacon: the page never sees its failure
            logger.exception("missing_i18n_key report failed")
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- translator workbench (X-01-T23) ------------------------------------------------------------


class TranslationSaveSerializer(serializers.Serializer[Any]):
    fr = serializers.CharField(allow_blank=True, trim_whitespace=False, max_length=5000)
    status = serializers.ChoiceField(choices=["translated", "approved"], default="translated")


def _surface(value: str) -> str:
    from .workbench import SURFACES

    if value not in SURFACES:
        raise serializers.ValidationError({"surface": [f"one of {', '.join(SURFACES)}"]})
    return value


class PlatformTranslationsView(APIView):
    required_feature = CORE

    @requires_permission(CONSOLE_VIEW.key)
    @extend_schema(
        operation_id="platform_translations_list",
        summary="Messages with English source, French text, status, screenshot, glossary hints",
        responses={200: dict},
    )
    def get(self, request: Request) -> Response:
        from .workbench import listing

        params = request.query_params
        status_filter = params.get("status", "")
        if status_filter and status_filter not in (
            "missing",
            "needs_review",
            "translated",
            "approved",
        ):
            raise serializers.ValidationError({"status": ["unknown status"]})
        try:
            page = max(int(params.get("page", "1")), 1)
        except ValueError:
            page = 1
        return Response(
            listing(
                _surface(params.get("surface", "frontend")),
                status_filter,
                (params.get("q") or "").strip()[:200],
                page,
            )
        )


class PlatformTranslationDetailView(APIView):
    required_feature = CORE

    @requires_permission(CATALOGUE_MANAGE.key)  # the platform's own message catalogue
    @extend_schema(
        operation_id="platform_translation_update",
        summary="Save a French text through the translation server (TMS)",
        request=TranslationSaveSerializer,
        responses={200: dict},
    )
    def patch(self, request: Request, surface: str, key: str) -> Response:
        from dataclasses import asdict

        from .workbench import find, save

        incoming = TranslationSaveSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        surface = _surface(surface)
        before = find(surface, key)
        row = save(surface, key, incoming.validated_data["fr"], incoming.validated_data["status"])
        record(
            "i18n.translation.updated",
            organisation=None,
            object_type="i18n.message",
            object_id=f"{surface}:{key}"[:100],
            object_label=key[:200],
            changes={
                "fr": [before.target if before else "", row.target],
                "status": [before.status if before else "", row.status],
            },
            actor=request.user,
        )
        return Response(asdict(row))
