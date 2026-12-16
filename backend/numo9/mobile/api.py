"""The app's own endpoints, under ``/api/v1/mobile/`` (Y-01).

Devices (Y-01-T14) — the signed-in person's own devices only (another person's id: 404):

- ``GET /mobile/devices`` — the person's signed-in devices;
- ``POST /mobile/devices`` — register or update this installation (idempotent per
  ``device_id``): ``201`` the first time, ``200`` after;
- ``DELETE /mobile/devices/{id}`` — sign the device out (its tokens revoked): ``204``.

Start-up configuration (Y-01-T15, ``config.py``) — open to signed-out callers:

- ``GET /mobile/config`` — supported versions, flags, links;
- ``GET / PUT /platform/mobile/release`` — the console's version policy
  (``platform.flags.manage``).

Push notifications (Y-01-T26, ``numo9.notifications.push``):

- ``GET / PATCH /mobile/preferences`` — ``{"show_amounts": bool}`` (lock-screen privacy);
- ``GET /platform/mobile/devices?email=`` and ``POST /platform/mobile/test-push
  {"device": id}`` — the console's "send test push to device" (``platform.flags.manage``).

Authentication: the app's bearer access token (``numo9.mobile.auth``), or a web session.
"""

from __future__ import annotations

import re
from typing import Any, cast

from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.catalogue.drf import CORE
from numo9.rbac.drf import AUTHENTICATED, PUBLIC, RequiresPermission, requires_permission
from numo9.rbac.permissions import FLAGS_MANAGE

from . import config, devices
from .auth import REQUEST_TOKEN
from .client import VERSION_RE as VERSION
from .models import PLATFORMS, MobileDevice

DEVICE_ID = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
PUSH_TOKEN = re.compile(r"^Expo(nent)?PushToken\[[A-Za-z0-9_-]{8,200}\]$")


class DeviceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(source="public_id", read_only=True)
    device_id = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True, help_text='"iPhone 15 · Numo9 1.0.0"')
    platform = serializers.ChoiceField(choices=list(PLATFORMS), read_only=True)
    model = serializers.CharField(source="device_model", read_only=True)
    os_version = serializers.CharField(read_only=True)
    app_version = serializers.CharField(read_only=True)
    push_enabled = serializers.SerializerMethodField(
        help_text="A push token is registered and Expo still accepts it"
    )
    is_current = serializers.SerializerMethodField(help_text="The device making this request")
    last_seen_at = serializers.DateTimeField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)

    def get_push_enabled(self, device: MobileDevice) -> bool:
        return bool(device.push_token) and device.push_token_revoked_at is None

    def get_is_current(self, device: MobileDevice) -> bool:
        family = self.context.get("family")
        return family is not None and device.token_family == family


class DeviceListSerializer(serializers.Serializer[Any]):
    results = DeviceSerializer(many=True)


class DeviceRegisterSerializer(serializers.Serializer[Any]):
    device_id = serializers.CharField(
        max_length=128, help_text="The installation's own id (stable until reinstalled)"
    )
    platform = serializers.ChoiceField(choices=list(PLATFORMS))
    model = serializers.CharField(
        source="device_model", max_length=100, required=False, allow_blank=True
    )
    os_version = serializers.CharField(max_length=32, required=False, allow_blank=True)
    app_version = serializers.CharField(max_length=32)
    push_token = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        allow_null=True,
        help_text="Expo push token; empty or null removes it, absent keeps the current one",
    )

    def validate_device_id(self, value: str) -> str:
        if not DEVICE_ID.match(value):
            raise serializers.ValidationError(
                _("Use 8 to 128 letters, digits, dots, colons, dashes or underscores.")
            )
        return value

    def validate_app_version(self, value: str) -> str:
        if not VERSION.match(value):
            raise serializers.ValidationError(_("Enter a version number such as 1.0.0."))
        return value

    def validate_push_token(self, value: str | None) -> str:
        if value and not PUSH_TOKEN.match(value):
            raise serializers.ValidationError(
                _("This isn't an Expo push token (ExponentPushToken[…]).")
            )
        return value or ""


def _family(request: Request) -> Any:
    token = getattr(request._request, REQUEST_TOKEN, None)
    return devices.family_of(token) if token is not None else None


class DeviceListView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="mobile_devices_list",
        summary="The signed-in person's devices in the Numo9 app",
        responses=DeviceListSerializer,
    )
    def get(self, request: Request) -> Response:
        rows = devices.active(request.user)
        context = {"family": _family(request)}
        return Response({"results": DeviceSerializer(rows, many=True, context=context).data})

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="mobile_devices_register",
        summary="Register or update this installation of the app (idempotent per device_id)",
        request=DeviceRegisterSerializer,
        responses={200: DeviceSerializer, 201: DeviceSerializer},
    )
    def post(self, request: Request) -> Response:
        body = DeviceRegisterSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        token = getattr(request._request, REQUEST_TOKEN, None)
        device, created = devices.register(request.user, dict(body.validated_data), token)
        context = {"family": device.token_family if token is not None else None}
        return Response(
            DeviceSerializer(device, context=context).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class DeviceDetailView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="mobile_devices_revoke",
        summary="Sign a device out of the app (its tokens are revoked at once)",
        responses={204: None},
    )
    def delete(self, request: Request, public_id: str) -> Response:
        device = get_object_or_404(devices.active(request.user), public_id=public_id)
        devices.revoke(device, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- start-up configuration (Y-01-T15) --------------------------------------------------------


class PlatformVersionsSerializer(serializers.Serializer[Any]):
    minimum = serializers.CharField(help_text="Older versions must update before anything else")
    latest = serializers.CharField(allow_null=True, help_text="Newest version in the store")
    store_url = serializers.URLField()


class VersionsSerializer(serializers.Serializer[Any]):
    ios = PlatformVersionsSerializer()
    android = PlatformVersionsSerializer()


class ClientStatusSerializer(serializers.Serializer[Any]):
    platform = serializers.ChoiceField(choices=list(PLATFORMS))
    app_version = serializers.CharField()
    update_required = serializers.BooleanField()
    update_available = serializers.BooleanField()


class UrlsSerializer(serializers.Serializer[Any]):
    support = serializers.URLField()
    privacy = serializers.URLField()
    terms = serializers.URLField()
    status = serializers.URLField()


class MobileConfigSerializer(serializers.Serializer[Any]):
    versions = VersionsSerializer()
    client = ClientStatusSerializer(
        allow_null=True, help_text="This app (from the X-Client header); null without it"
    )
    flags = serializers.DictField(child=serializers.BooleanField())
    organisation = serializers.UUIDField(
        allow_null=True, help_text="The organisation the flags were evaluated for (X-Numo9-Org)"
    )
    urls = UrlsSerializer()


class MobileConfigView(APIView):
    # AllowAny adds nothing to RequiresPermission; it marks the operation open to signed-out
    # callers (the app checks its version before signing in).
    permission_classes = [RequiresPermission, AllowAny]
    required_feature = CORE

    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="mobile_config",
        summary="The app's start-up configuration: supported versions, feature flags, links",
        responses=MobileConfigSerializer,
    )
    def get(self, request: Request) -> Response:
        return Response(config.app_config(request._request))


class ReleasePolicySerializer(serializers.Serializer[Any]):
    min_version_ios = serializers.CharField(max_length=32, allow_blank=True, required=False)
    min_version_android = serializers.CharField(max_length=32, allow_blank=True, required=False)
    latest_version_ios = serializers.CharField(max_length=32, allow_blank=True, required=False)
    latest_version_android = serializers.CharField(max_length=32, allow_blank=True, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        problems = {
            name: [_("Enter a version number such as 1.0.0.")]
            for name, value in attrs.items()
            if value and not VERSION.match(value)
        }
        if problems:
            raise serializers.ValidationError(problems)
        return attrs


class ReleasePolicyView(APIView):
    required_feature = CORE

    @requires_permission(FLAGS_MANAGE.key)
    @extend_schema(
        operation_id="platform_mobile_release_get",
        summary="Supported app versions (empty = the deployment's default)",
        responses=ReleasePolicySerializer,
    )
    def get(self, request: Request) -> Response:
        return Response(config.release_policy())

    @requires_permission(FLAGS_MANAGE.key)
    @extend_schema(
        operation_id="platform_mobile_release_update",
        summary="Change the supported app versions — effective on the app's next start",
        request=ReleasePolicySerializer,
        responses=ReleasePolicySerializer,
    )
    def put(self, request: Request) -> Response:
        body = ReleasePolicySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(config.update_release_policy(dict(body.validated_data), request.user))


# ---- push notifications (Y-01-T26) ------------------------------------------------------------


class MobilePreferencesSerializer(serializers.Serializer[Any]):
    show_amounts = serializers.BooleanField(
        help_text="Show amounts in push notifications (off: amount-free text on the lock screen)"
    )


class MobilePreferencesView(APIView):
    required_feature = CORE

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="mobile_preferences",
        summary="My app-wide choices (amounts in push notifications)",
        responses=MobilePreferencesSerializer,
    )
    def get(self, request: Request) -> Response:
        from numo9.notifications.push import shows_amounts

        return Response({"show_amounts": shows_amounts(request.user)})

    @requires_permission(AUTHENTICATED)
    @extend_schema(
        operation_id="mobile_preferences_update",
        summary="Change my app-wide choices",
        request=MobilePreferencesSerializer,
        responses=MobilePreferencesSerializer,
    )
    def patch(self, request: Request) -> Response:
        from .models import MobilePreferences

        body = MobilePreferencesSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        row, _created = MobilePreferences.objects.update_or_create(
            user=cast(User, request.user),
            defaults={"show_amounts": body.validated_data["show_amounts"]},
        )
        return Response({"show_amounts": row.show_amounts})


class ConsoleDeviceSerializer(DeviceSerializer):
    revoked_at = serializers.DateTimeField(read_only=True)


class ConsoleDeviceListSerializer(serializers.Serializer[Any]):
    results = ConsoleDeviceSerializer(many=True)


class ConsoleDevicesView(APIView):
    required_feature = CORE

    @requires_permission(FLAGS_MANAGE.key)
    @extend_schema(
        operation_id="platform_mobile_devices",
        summary="A person's app devices, by email (for the test push)",
        parameters=[
            OpenApiParameter("email", str, required=True, description="The person's email")
        ],
        responses=ConsoleDeviceListSerializer,
    )
    def get(self, request: Request) -> Response:
        from numo9.accounts.models import normalise_email

        email = normalise_email(str(request.query_params.get("email", "")))
        rows = (
            MobileDevice.objects.filter(user__email=email) if email else MobileDevice.objects.none()
        )
        return Response({"results": ConsoleDeviceSerializer(rows, many=True).data})


class TestPushRequestSerializer(serializers.Serializer[Any]):
    device = serializers.UUIDField(help_text="The device's id")


class TestPushResultSerializer(serializers.Serializer[Any]):
    message = serializers.IntegerField(help_text="The queued push message")
    device = serializers.UUIDField()


class ConsoleTestPushView(APIView):
    required_feature = CORE

    @requires_permission(FLAGS_MANAGE.key)
    @extend_schema(
        operation_id="platform_mobile_test_push",
        summary="Send a test push notification to one device (no amounts, no personal data)",
        request=TestPushRequestSerializer,
        responses={202: TestPushResultSerializer},
    )
    def post(self, request: Request) -> Response:
        from numo9.audit.service import record
        from numo9.i18n import errors
        from numo9.i18n.errors import api_error
        from numo9.notifications.push import push_devices, send_test_push

        body = TestPushRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        device = get_object_or_404(MobileDevice, public_id=body.validated_data["device"])
        if not push_devices(device.user).filter(pk=device.pk).exists():
            raise api_error(errors.MOBILE_PUSH_UNAVAILABLE)
        message = send_test_push(device)
        record(
            "mobile.push.test_sent", organisation=None, obj=device, actor=request.user, changes={}
        )
        return Response(
            {"message": message, "device": str(device.public_id)}, status=status.HTTP_202_ACCEPTED
        )
