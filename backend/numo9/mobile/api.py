"""The app's own endpoints, under ``/api/v1/mobile/`` (Y-01).

Devices (Y-01-T14) — the signed-in person's own devices only (another person's id: 404):

- ``GET /mobile/devices`` — the person's signed-in devices;
- ``POST /mobile/devices`` — register or update this installation (idempotent per
  ``device_id``): ``201`` the first time, ``200`` after;
- ``DELETE /mobile/devices/{id}`` — sign the device out (its tokens revoked): ``204``.

Authentication: the app's bearer access token (``numo9.mobile.auth``), or a web session.
"""

from __future__ import annotations

import re
from typing import Any

from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE
from numo9.rbac.drf import AUTHENTICATED, requires_permission

from . import devices
from .auth import REQUEST_TOKEN
from .models import PLATFORMS, MobileDevice

DEVICE_ID = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
VERSION = re.compile(r"^\d{1,4}(\.\d{1,4}){0,3}([-+][0-9A-Za-z.-]{1,32})?$")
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
