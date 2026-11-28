"""Organisation dashboard routes (K-05-T06), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(f"{ORG}dashboard", api.DashboardView.as_view(), name="org-dashboard"),
    path(f"{ORG}dashboard/reset", api.DashboardResetView.as_view(), name="org-dashboard-reset"),
    path(
        f"{ORG}dashboard/widgets/<slug:key>",
        api.WidgetDataView.as_view(),
        name="org-dashboard-widget",
    ),
]
