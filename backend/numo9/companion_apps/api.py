"""Organisation API of companion apps (W-02-T16) — Settings › Numo9 apps, under
``/api/v1/o/<org>/apps/``.

Reading (``organisation.profile.view``: owners, admins, the organisation's accountant…):

- ``apps`` — GET the catalogue: every registered app (draft and retired ones excepted) as a tile
  with its state — ``installed``, ``included`` (in the package), ``addon`` (with its CAD price),
  ``coming_soon`` (planned apps such as Numo9 Commerce, never installable) or ``unavailable``
  (with the reason and the fix in words). Numo9-owned apps only: there is no other publisher;
- ``apps/<key>`` — GET one app: description, every scope in plain language (read / write), the
  billing summary, what stops and what stays on uninstall, the current installation (pending
  upgrade with its added scopes) and the earlier, uninstalled ones;
- ``apps/installations/<id>/activity`` — GET the installation's API calls (W-01 request log of its
  client, no bodies), webhook deliveries and health.

Changing (``organisation.settings.manage``: owners and admins — checked again by the services):

- ``apps/<key>/install`` — POST ``{"consent": [scopes]}`` (exactly the scopes shown) → 201 with
  the installation (200 when it was already installed);
- ``apps/<key>/uninstall`` — POST → 200: tokens revoked, webhooks removed, data kept;
- ``apps/<key>/accept-upgrade`` — POST ``{"consent": [scopes]}`` (the new version's);
- ``apps/<key>/suspend`` — POST ``{"reason"}`` / ``apps/<key>/resume`` — POST: the
  organisation's kill switch.

Errors are the catalogue's (``companion_apps.*``), e.g. 402 ``companion_apps.not_in_package``,
402 ``companion_apps.billing_blocked``, 409 ``companion_apps.coming_soon``. Another
organisation's installation is a 404. Feature ``CORE``: every organisation sees its Numo9 apps.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework import status as http
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.i18n.errors import api_error
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import errors, killswitch, presenter, services, upgrades
from .activity import activity
from .models import AppInstallation, AppStatus, CompanionApp

VIEW = "organisation.profile.view"
MANAGE = services.MANAGE
LISTED = (AppStatus.AVAILABLE, AppStatus.PLANNED)


class ScopeOut(serializers.Serializer[Any]):
    name = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]  # the scope's label
    description = serializers.CharField()
    access = serializers.ChoiceField(choices=["read", "write"])


class TileInstallationOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    status = serializers.CharField()
    billing = serializers.CharField()
    pending_consent = serializers.BooleanField()


class TileOut(serializers.Serializer[Any]):
    key = serializers.CharField()
    name = serializers.CharField()
    summary = serializers.CharField()
    icon = serializers.CharField()
    publisher = serializers.CharField()
    state = serializers.ChoiceField(
        choices=["installed", "included", "addon", "coming_soon", "unavailable"]
    )
    price_monthly = serializers.CharField(allow_null=True)
    currency = serializers.CharField()
    installable = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    reason_text = serializers.CharField(allow_blank=True)
    version = serializers.CharField(allow_null=True)
    installation = TileInstallationOut(allow_null=True)


class CatalogueOut(serializers.Serializer[Any]):
    apps = TileOut(many=True)


class PersonOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()


class UpgradeOut(serializers.Serializer[Any]):
    version = serializers.CharField()
    scopes = ScopeOut(many=True)
    added_scopes = ScopeOut(many=True)
    deadline = serializers.DateTimeField(allow_null=True)


class InstallationOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    app = serializers.CharField()
    status = serializers.CharField()
    version = serializers.CharField()
    granted_scopes = ScopeOut(many=True)
    billing = serializers.CharField()
    sandbox = serializers.BooleanField()
    consent_by = PersonOut(allow_null=True)
    consent_at = serializers.DateTimeField(allow_null=True)
    installed_at = serializers.DateTimeField(allow_null=True)
    suspended_at = serializers.DateTimeField(allow_null=True)
    suspended_reason = serializers.CharField(allow_blank=True)
    uninstalled_at = serializers.DateTimeField(allow_null=True)
    uninstalled_by = PersonOut(allow_null=True)
    pending_upgrade = UpgradeOut(allow_null=True)


class DetailOut(TileOut):
    description = serializers.CharField()
    scopes = ScopeOut(many=True)
    events = serializers.ListField(child=serializers.CharField())
    billing_summary = serializers.CharField(allow_blank=True)
    stops_on_uninstall = serializers.ListField(child=serializers.CharField())
    stays_on_uninstall = serializers.ListField(child=serializers.CharField())
    current = InstallationOut(allow_null=True)
    history = InstallationOut(many=True)


class ConsentIn(serializers.Serializer[Any]):
    consent = serializers.ListField(child=serializers.CharField(max_length=40), allow_empty=True)


class ReasonIn(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=300, allow_blank=True, required=False, default="")


class CallOut(serializers.Serializer[Any]):
    at = serializers.DateTimeField()
    method = serializers.CharField()
    path = serializers.CharField()
    status_code = serializers.IntegerField()
    latency_ms = serializers.IntegerField()


class DeliveryOut(serializers.Serializer[Any]):
    at = serializers.DateTimeField()
    event_type = serializers.CharField()
    attempt = serializers.IntegerField()
    status = serializers.CharField()
    status_code = serializers.IntegerField(allow_null=True)
    error = serializers.CharField(allow_blank=True)


class HealthOut(serializers.Serializer[Any]):
    state = serializers.ChoiceField(choices=["healthy", "failing", "idle", "suspended"])
    last_call_at = serializers.DateTimeField(allow_null=True)
    last_success_at = serializers.DateTimeField(allow_null=True)
    failure_count = serializers.IntegerField()
    failing_since = serializers.DateTimeField(allow_null=True)
    message = serializers.CharField(allow_blank=True)


class ActivityOut(serializers.Serializer[Any]):
    installation = InstallationOut()
    health = HealthOut()
    calls = CallOut(many=True)
    deliveries = DeliveryOut(many=True)


def _listed_app(key: str) -> CompanionApp:
    """An app the organisation can see: available or planned, or one it has installed (a
    retired app stays manageable — uninstall — for the organisations that have it)."""
    app = services.app_by_key(key)
    if app.status not in LISTED and services.current_installation(current_org(), app) is None:
        raise api_error(errors.APP_NOT_FOUND)
    return app


def _detail(app: CompanionApp) -> dict[str, Any]:
    organisation = current_org()
    current = services.current_installation(organisation, app)
    return presenter.detail(app, organisation, current, services.history(organisation, app))


def _consent(request: Request) -> list[str]:
    payload = ConsentIn(data=request.data)
    payload.is_valid(raise_exception=True)
    return list(payload.validated_data["consent"])


class AppCatalogueView(APIView):
    required_feature = CORE

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="apps_list",
        summary="Numo9 apps: every Numo9-owned app with its tile state for this organisation",
        responses=CatalogueOut,
        tags=["Numo9 apps"],
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        installed = {
            row.app_id: row
            for row in AppInstallation.objects.filter(deleted_at__isnull=True)
            .exclude(status="uninstalled")
            .select_related("app")
        }
        apps = CompanionApp.objects.filter(
            Q(status__in=LISTED) | Q(pk__in=list(installed))
        ).order_by("sort", "key")
        tiles = [presenter.tile(app, organisation, installed.get(app.pk)) for app in apps]
        return Response(CatalogueOut({"apps": tiles}).data)


class AppDetailView(APIView):
    required_feature = CORE

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="apps_retrieve",
        summary="One Numo9 app: scopes, billing, installation and history",
        responses=DetailOut,
        tags=["Numo9 apps"],
    )
    def get(self, request: Request, org: Any, key: str) -> Response:
        return Response(DetailOut(_detail(_listed_app(key))).data)


class AppInstallView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="apps_install",
        summary="Install the app with consent to exactly its scopes",
        request=ConsentIn,
        responses={200: DetailOut, 201: DetailOut},
        tags=["Numo9 apps"],
    )
    def post(self, request: Request, org: Any, key: str) -> Response:
        app = _listed_app(key)
        _row, created = services.install(
            current_org(), app.key, user=request.user, consent=_consent(request)
        )
        code = http.HTTP_201_CREATED if created else http.HTTP_200_OK
        return Response(DetailOut(_detail(app)).data, status=code)


class AppUninstallView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="apps_uninstall",
        summary="Uninstall: revoke access and webhooks now; data stays",
        request=None,
        responses=DetailOut,
        tags=["Numo9 apps"],
    )
    def post(self, request: Request, org: Any, key: str) -> Response:
        app = _listed_app(key)
        services.uninstall(current_org(), app.key, user=request.user)
        return Response(DetailOut(_detail(app)).data)


class AppAcceptUpgradeView(APIView):
    required_feature = CORE

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="apps_accept_upgrade",
        summary="Accept the new version's permissions",
        request=ConsentIn,
        responses=DetailOut,
        tags=["Numo9 apps"],
    )
    def post(self, request: Request, org: Any, key: str) -> Response:
        app = _listed_app(key)
        upgrades.accept_upgrade(
            current_org(), app.key, user=request.user, consent=_consent(request)
        )
        return Response(DetailOut(_detail(app)).data)


class AppSuspendView(APIView):
    required_feature = CORE
    toggle = "suspend"

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="apps_suspend",
        summary="Switch the app off for this organisation (its calls refused, webhooks paused)",
        request=ReasonIn,
        responses=DetailOut,
        tags=["Numo9 apps"],
    )
    def post(self, request: Request, org: Any, key: str) -> Response:
        app = _listed_app(key)
        if self.toggle == "suspend":
            payload = ReasonIn(data=request.data)
            payload.is_valid(raise_exception=True)
            killswitch.suspend(
                current_org(), app.key, user=request.user, reason=payload.validated_data["reason"]
            )
        else:
            killswitch.resume(current_org(), app.key, user=request.user)
        return Response(DetailOut(_detail(app)).data)


class InstallationActivityView(APIView):
    required_feature = CORE
    queryset = AppInstallation._base_manager.none()

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="apps_installation_activity",
        summary="API calls, webhook deliveries and health of one installation",
        responses=ActivityOut,
        tags=["Numo9 apps"],
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        row = (
            AppInstallation.objects.select_related(
                "app", "app_version", "pending_version", "oauth_client", "consent_by"
            )
            .filter(public_id=public_id, deleted_at__isnull=True)
            .first()
        )
        if row is None:
            raise api_error(errors.INSTALLATION_NOT_FOUND)
        return Response(ActivityOut(activity(row)).data)


class AppResumeView(AppSuspendView):
    toggle = "resume"

    @requires_permission(MANAGE)
    @extend_schema(
        operation_id="apps_resume",
        summary="Switch the app back on for this organisation",
        request=None,
        responses=DetailOut,
        tags=["Numo9 apps"],
    )
    def post(self, request: Request, org: Any, key: str) -> Response:
        return super().post(request, org, key)
