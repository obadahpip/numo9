"""UAT sign-off sheet routes (T-02-T03), mounted under /api/v1/."""

from django.urls import path

from . import api

urlpatterns = [
    path("platform/uat/runs", api.RunListView.as_view(), name="uat-runs"),
    path("platform/uat/runs/<uuid:run_id>", api.RunDetailView.as_view(), name="uat-run"),
    path("platform/uat/runs/<uuid:run_id>/sign", api.RunSignView.as_view(), name="uat-run-sign"),
    path(
        "platform/uat/runs/<uuid:run_id>/export/<str:kind>",
        api.RunExportView.as_view(),
        name="uat-run-export",
    ),
    path("platform/uat/rows/<uuid:row_id>", api.RowDetailView.as_view(), name="uat-row"),
    path(
        "platform/uat/rows/<uuid:row_id>/evidence",
        api.RowEvidenceView.as_view(),
        name="uat-row-evidence",
    ),
    path(
        "platform/uat/evidence/<uuid:evidence_id>",
        api.EvidenceDetailView.as_view(),
        name="uat-evidence",
    ),
    path(
        "platform/uat/evidence/<uuid:evidence_id>/file",
        api.EvidenceFileView.as_view(),
        name="uat-evidence-file",
    ),
]
