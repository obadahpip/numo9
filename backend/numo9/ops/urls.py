"""Console routes of the Operations pages (S-04-T12, S-05-T09), mounted under /api/v1/."""

from django.urls import path

from . import api

urlpatterns = [
    path("platform/ops/monitoring", api.MonitoringView.as_view(), name="platform-ops-monitoring"),
    path("platform/ops/backups", api.BackupsView.as_view(), name="platform-ops-backups"),
    # Alert drill switch (S-04-T13).
    path("platform/ops/test-alert", api.TestAlertView.as_view(), name="platform-ops-test-alert"),
]
