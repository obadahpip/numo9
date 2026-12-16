"""Support routes (T-05H), mounted under /api/v1/."""

from django.urls import path

from . import api, console_api

urlpatterns = [
    path("support/requests", api.RequestListView.as_view(), name="support-requests"),
    path(
        "support/requests/<uuid:public_id>",
        api.RequestDetailView.as_view(),
        name="support-request",
    ),
    path(
        "support/account-deletion",
        api.AccountDeletionView.as_view(),
        name="support-account-deletion",
    ),
    path("platform/support/requests", console_api.QueueView.as_view(), name="support-queue"),
    path(
        "platform/support/requests/<uuid:public_id>/acknowledge",
        console_api.AcknowledgeView.as_view(),
        name="support-acknowledge",
    ),
    path(
        "platform/support/requests/<uuid:public_id>/screenshot",
        console_api.ScreenshotView.as_view(),
        name="support-screenshot",
    ),
    path(
        "platform/support/integrity", console_api.IntegrityView.as_view(), name="support-integrity"
    ),
    path(
        "platform/support/dashboard", console_api.DashboardView.as_view(), name="support-dashboard"
    ),
]
