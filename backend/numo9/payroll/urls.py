"""Payroll routes, under /api/v1/: the constants in use (N-01-T06); a pay run's summary, approve
and post for wizard steps 4–5 (N-02-T18)."""

from django.urls import path

from . import api, runs_api

ORG = "o/<uuid:org>/payroll/"

urlpatterns = [
    path(f"{ORG}constants", api.PayrollConstantsView.as_view(), name="payroll-constants"),
    path(
        f"{ORG}runs/<uuid:public_id>",
        runs_api.PayRunSummaryView.as_view(),
        name="payroll-run-summary",
    ),
    path(
        f"{ORG}runs/<uuid:public_id>/approve",
        runs_api.PayRunApproveView.as_view(),
        name="payroll-run-approve",
    ),
    path(
        f"{ORG}runs/<uuid:public_id>/post",
        runs_api.PayRunPostView.as_view(),
        name="payroll-run-post",
    ),
]
