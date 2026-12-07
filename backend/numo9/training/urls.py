"""Training library routes (T-03-T15), mounted under /api/v1/."""

from django.urls import path

from . import api

urlpatterns = [
    path("training/sessions", api.SessionListView.as_view(), name="training-sessions"),
    path(
        "training/sessions/<str:session_id>",
        api.SessionDetailView.as_view(),
        name="training-session",
    ),
    path(
        "training/sessions/<str:session_id>/watched",
        api.WatchedView.as_view(),
        name="training-session-watched",
    ),
]
