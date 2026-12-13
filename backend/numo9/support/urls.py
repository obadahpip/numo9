"""Support routes (T-05H), mounted under /api/v1/."""

from django.urls import path

from . import api

urlpatterns = [
    path("support/requests", api.RequestListView.as_view(), name="support-requests"),
    path(
        "support/requests/<uuid:public_id>",
        api.RequestDetailView.as_view(),
        name="support-request",
    ),
]
