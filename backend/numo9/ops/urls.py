"""Console routes of the Operations pages (S-04-T12, S-05-T09), mounted under /api/v1/."""

from django.urls import path

from . import api

urlpatterns = [
    path("platform/ops/monitoring", api.MonitoringView.as_view(), name="platform-ops-monitoring"),
]
