"""Leads in the platform console (Q-02-T08), mounted under /api/v1/."""

from django.urls import path

from . import console

urlpatterns = [
    path("platform/leads", console.PlatformLeadListView.as_view(), name="platform-leads"),
    path(
        "platform/leads/export",
        console.PlatformLeadExportView.as_view(),
        name="platform-leads-export",
    ),
    path(
        "platform/leads/assignees",
        console.PlatformLeadAssigneesView.as_view(),
        name="platform-leads-assignees",
    ),
    path(
        "platform/leads/<uuid:lead_id>",
        console.PlatformLeadDetailView.as_view(),
        name="platform-lead",
    ),
]
