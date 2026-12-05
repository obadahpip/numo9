"""People (HR) routes (M-01), under /api/v1/."""

from django.urls import path

from . import api, reveal_api

ORG = "o/<uuid:org>/"
WORKER = f"{ORG}people/workers/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}people/workers", api.WorkerListView.as_view(), name="people-workers"),
    path(f"{ORG}people/workers/export", api.WorkerExportView.as_view(), name="people-export"),
    path(f"{ORG}people/workers/import", api.WorkerImportView.as_view(), name="people-import"),
    path(WORKER, api.WorkerDetailView.as_view(), name="people-worker"),
    path(f"{WORKER}/status", api.WorkerStatusView.as_view(), name="people-worker-status"),
    path(
        f"{WORKER}/reveal-sin", reveal_api.RevealSinView.as_view(), name="people-worker-reveal-sin"
    ),
    path(
        f"{WORKER}/reveal-bank",
        reveal_api.RevealBankView.as_view(),
        name="people-worker-reveal-bank",
    ),
]
