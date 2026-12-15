"""Console API of the companion-app registry (W-02-T17), under ``/api/v1/platform/companion-apps``.

Platform console only: anyone without a platform role gets **404** (the registry doesn't exist for
organisations and practices — no leak), a platform user without two-factor authentication 403
(``auth.two_factor_required``), a platform user without ``platform.apps.manage`` (support) 403.

- ``companion-apps`` — GET the registry (status, versions, live installations — demo sandboxes
  left out, kill switch); POST ``{"manifest": {…}}`` registers a Numo9-owned app / a new draft
  version (400 with every manifest problem; a third-party publisher is refused);
- ``companion-apps/lint`` — POST ``{"manifest": {…}}`` → ``{"problems": [...]}`` (the editor's
  live lint; stores nothing);
- ``companion-apps/<key>`` — GET one app with its versions (manifest, scopes, status, approval);
  PATCH ``{"status": "available" | "planned" | "retired"}``;
- ``companion-apps/<key>/versions/<version>/approve`` — POST: draft → approved (installations
  upgrade or wait for consent);
- ``companion-apps/<key>/kill`` — POST ``{"on": false, "reason"}``: the platform kill switch;
  ``companion-apps/<key>/versions/<version>/kill`` — POST ``{"on": false}``;
- ``companion-apps/<key>/installations`` — GET the installations per organisation.

Every change is in the platform audit log.
"""

from __future__ import annotations

from typing import Any, cast

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework import status as http
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import AUTHENTICATED, requires_permission

from . import killswitch, registry
from .manifest import ManifestInvalid
from .metrics import install_counts
from .models import AppInstallation, AppStatus, AppVersion, CompanionApp, InstallStatus
from .permissions import APPS_MANAGE
from .presenter import person, price, scope_rows
from .services import app_by_key


def platform_manager(request: Request) -> Any:
    """The signed-in platform user holding ``platform.apps.manage``; 404 for everyone else."""
    from numo9.platform.api import platform_user

    user, permissions = platform_user(request)  # 404 outside the platform, 403 without 2FA
    if APPS_MANAGE.key not in permissions:
        raise PermissionDenied
    return user


class ManifestIn(serializers.Serializer[Any]):
    manifest = serializers.JSONField()


class StatusIn(serializers.Serializer[Any]):
    status = serializers.ChoiceField(
        choices=[AppStatus.AVAILABLE, AppStatus.PLANNED, AppStatus.RETIRED]
    )


class KillIn(serializers.Serializer[Any]):
    on = serializers.BooleanField()
    reason = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")


def _moment(value: Any) -> str | None:
    return value.isoformat() if value else None


def version_body(version: AppVersion) -> dict[str, Any]:
    return {
        "id": str(version.public_id),
        "version": version.version,
        "status": version.status,
        "scopes": scope_rows(list(version.scopes)),
        "events": list(version.events),
        "manifest": version.manifest,
        "approved_by": person(version.approved_by),
        "approved_at": _moment(version.approved_at),
        "retire_deadline": _moment(version.retire_deadline),
        "disabled": version.is_disabled,
        "created_at": _moment(version.created_at),
    }


def app_body(app: CompanionApp, counts: dict[str, int] | None = None) -> dict[str, Any]:
    latest = app.latest_approved()
    counts = install_counts() if counts is None else counts
    return {
        "key": app.key,
        "name": {"en": app.name.get("en", ""), "fr": app.name.get("fr", "")},
        "publisher": "Numo9",
        "product": app.product_code,
        "status": app.status,
        "icon": app.icon,
        "included_in_founding": app.included_in_founding,
        "price_monthly": price(app),
        "disabled": app.is_disabled,
        "disabled_reason": app.disabled_reason,
        "latest_version": latest.version if latest else None,
        "installations": counts.get(app.key, 0),
    }


def _detail(app: CompanionApp) -> dict[str, Any]:
    body = app_body(app)
    body["description"] = app.description
    body["versions"] = [
        version_body(v) for v in app.versions.select_related("approved_by").order_by("-pk")
    ]
    return body


def _version(app: CompanionApp, number: str) -> AppVersion:
    found = AppVersion.objects.filter(app=app, version=number).first()
    if found is None:
        from numo9.i18n.errors import api_error

        from .errors import APP_NOT_FOUND

        raise api_error(APP_NOT_FOUND)
    return found


def _invalid(error: ManifestInvalid) -> Response:
    return Response(
        {
            "code": "companion_apps.manifest.invalid",
            "detail": str(error.problems[0].message),
            "problems": error.as_list(),
        },
        status=http.HTTP_400_BAD_REQUEST,
    )


class RegistryListView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)  # platform.apps.manage, checked here (else 404)
    @extend_schema(operation_id="platform_companion_apps_list", responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        platform_manager(request)
        counts = install_counts()
        apps = CompanionApp.objects.order_by("sort", "key")
        return Response({"apps": [app_body(app, counts) for app in apps]})

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="platform_companion_apps_register",
        request=ManifestIn,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request) -> Response:
        user = platform_manager(request)
        payload = ManifestIn(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            version = registry.register(payload.validated_data["manifest"], actor=user)
        except ManifestInvalid as invalid:
            return _invalid(invalid)
        return Response(_detail(version.app), status=http.HTTP_201_CREATED)


class LintView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="platform_companion_apps_lint",
        request=ManifestIn,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request: Request) -> Response:
        platform_manager(request)
        payload = ManifestIn(data=request.data)
        payload.is_valid(raise_exception=True)
        problems = registry.lint(payload.validated_data["manifest"])
        return Response({"problems": [p.as_dict() for p in problems]})


class RegistryDetailView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(operation_id="platform_companion_apps_retrieve", responses=OpenApiTypes.OBJECT)
    def get(self, request: Request, key: str) -> Response:
        platform_manager(request)
        return Response(_detail(app_by_key(key)))

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="platform_companion_apps_update",
        request=StatusIn,
        responses=OpenApiTypes.OBJECT,
    )
    def patch(self, request: Request, key: str) -> Response:
        user = platform_manager(request)
        payload = StatusIn(data=request.data)
        payload.is_valid(raise_exception=True)
        app = registry.set_status(app_by_key(key), payload.validated_data["status"], actor=user)
        return Response(_detail(app))


class ApproveVersionView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="platform_companion_apps_approve", request=None, responses=OpenApiTypes.OBJECT
    )
    def post(self, request: Request, key: str, version: str) -> Response:
        user = platform_manager(request)
        app = app_by_key(key)
        try:
            registry.approve_version(_version(app, version), actor=user)
        except ManifestInvalid as invalid:
            return _invalid(invalid)
        return Response(_detail(app_by_key(key)))


class KillView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="platform_companion_apps_kill", request=KillIn, responses=OpenApiTypes.OBJECT
    )
    def post(self, request: Request, key: str, version: str | None = None) -> Response:
        user = platform_manager(request)
        payload = KillIn(data=request.data)
        payload.is_valid(raise_exception=True)
        app = app_by_key(key)
        on = cast(bool, payload.validated_data["on"])
        if version is None:
            killswitch.switch_app(app, on=on, actor=user, reason=payload.validated_data["reason"])
        else:
            killswitch.switch_version(_version(app, version), on=on, actor=user)
        return Response(_detail(app_by_key(key)))


class VersionKillView(KillView):
    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="platform_companion_apps_version_kill",
        request=KillIn,
        responses=OpenApiTypes.OBJECT,
    )
    def post(self, request: Request, key: str, version: str | None = None) -> Response:
        return super().post(request, key, version)


class InstallationListView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="platform_companion_apps_installations", responses=OpenApiTypes.OBJECT
    )
    def get(self, request: Request, key: str) -> Response:
        platform_manager(request)
        app = app_by_key(key)
        rows = (
            AppInstallation._base_manager.filter(app=app, deleted_at__isnull=True)
            .select_related("organisation", "app_version")
            .order_by("-created_at", "-pk")[:500]
        )
        return Response(
            {
                "installations": [
                    {
                        "id": str(row.public_id),
                        "organisation": {
                            "id": str(row.organisation.public_id),
                            "name": row.organisation.name,
                        },
                        "status": row.status,
                        "version": row.app_version.version,
                        "billing": row.billing,
                        "sandbox": row.sandbox,
                        "pending_consent": row.pending_consent,
                        "installed_at": _moment(row.created_at),
                        "uninstalled_at": _moment(row.uninstalled_at),
                    }
                    for row in rows
                ],
                "active": sum(
                    1 for r in rows if r.status != InstallStatus.UNINSTALLED and not r.sandbox
                ),
            }
        )
