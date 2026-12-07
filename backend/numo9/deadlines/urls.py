"""Deadline calendar routes, mounted under /api/v1/ (O-04)."""

from django.urls import path

from . import api

urlpatterns = [
    # The practice calendar (O-04-T12).
    path("practice/deadlines", api.DeadlineListView.as_view(), name="practice-deadlines"),
    path(
        "practice/deadlines/<uuid:deadline_id>",
        api.DeadlineDetailView.as_view(),
        name="practice-deadline",
    ),
]
