"""Resumable upload sessions (Y-02-T32), under /api/v1/ — organisation from X-Numo9-Org."""

from django.urls import path

from . import upload_session_api as api

BASE = "documents/upload-sessions"

urlpatterns = [
    path(BASE, api.UploadSessionListView.as_view(), name="upload-sessions"),
    path(f"{BASE}/<uuid:public_id>", api.UploadSessionDetailView.as_view(), name="upload-session"),
    path(
        f"{BASE}/<uuid:public_id>/complete",
        api.UploadSessionCompleteView.as_view(),
        name="upload-session-complete",
    ),
]
