"""Adjusted trial balance and proposed adjustments routes (K-10-T06), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(f"{ORG}reports/adjusted-tb", api.AdjustedTrialBalanceView.as_view(), name="adjusted-tb"),
    path(
        f"{ORG}reports/adjusted-tb/working-paper",
        api.WorkingPaperView.as_view(),
        name="adjusted-tb-working-paper",
    ),
    path(
        f"{ORG}reports/proposed-adjustments",
        api.ProposedAdjustmentListView.as_view(),
        name="proposed-adjustments",
    ),
    path(
        f"{ORG}reports/proposed-adjustments/post",
        api.ProposedAdjustmentPostView.as_view(),
        name="proposed-adjustments-post",
    ),
    path(
        f"{ORG}reports/proposed-adjustments/<uuid:public_id>",
        api.ProposedAdjustmentDetailView.as_view(),
        name="proposed-adjustment",
    ),
]
