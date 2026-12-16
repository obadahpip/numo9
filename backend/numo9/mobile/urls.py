"""The app's endpoints (Y-01), mounted under /api/v1/."""

from django.urls import path

from . import api

urlpatterns = [
    path("mobile/devices", api.DeviceListView.as_view(), name="mobile-devices"),
    path("mobile/devices/<uuid:public_id>", api.DeviceDetailView.as_view(), name="mobile-device"),
    path("mobile/config", api.MobileConfigView.as_view(), name="mobile-config"),
    path(
        "platform/mobile/release", api.ReleasePolicyView.as_view(), name="platform-mobile-release"
    ),
]
