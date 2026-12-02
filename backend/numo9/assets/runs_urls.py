"""Depreciation-run routes, under /api/v1/ (I-02-T11): ``o/<org>/assets/depreciation-runs…`` and
``o/<org>/assets/continuity`` (``runs_api``). Included from ``numo9.urls`` beside the register's
``numo9.assets.urls``: the fixed paths never match the register's ``assets/<uuid>`` route."""

from django.urls import path

from . import runs_api

ORG = "o/<uuid:org>/"
RUNS = f"{ORG}assets/depreciation-runs"

urlpatterns = [
    path(RUNS, runs_api.RunListView.as_view(), name="assets-depreciation-runs"),
    path(f"{RUNS}/preview", runs_api.RunPreviewView.as_view(), name="assets-depreciation-preview"),
    path(f"{RUNS}/post", runs_api.RunPostView.as_view(), name="assets-depreciation-post"),
    path(
        f"{RUNS}/settings", runs_api.RunSettingsView.as_view(), name="assets-depreciation-settings"
    ),
    path(
        f"{RUNS}/<uuid:public_id>", runs_api.RunDetailView.as_view(), name="assets-depreciation-run"
    ),
    path(
        f"{RUNS}/<uuid:public_id>/rollback",
        runs_api.RunRollbackView.as_view(),
        name="assets-depreciation-rollback",
    ),
    path(f"{ORG}assets/continuity", runs_api.ContinuityView.as_view(), name="assets-continuity"),
]
