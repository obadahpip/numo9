"""Payroll routes, under /api/v1/: the constants in use (N-01-T06); pay schedules and pay runs
(N-02-T13; summary, approve and post since N-02-T18)."""

from django.urls import path

from . import api, runs_api, schedules_api

ORG = "o/<uuid:org>/payroll/"
RUN = f"{ORG}runs/<uuid:public_id>"
SCHEDULE = f"{ORG}schedules/<uuid:public_id>"
R = runs_api
S = schedules_api

urlpatterns = [
    path(f"{ORG}constants", api.PayrollConstantsView.as_view(), name="payroll-constants"),
    # Pay schedules (N-02-T13).
    path(f"{ORG}schedules", S.ScheduleListView.as_view(), name="payroll-schedules"),
    path(
        f"{ORG}schedules/preview",
        S.SchedulePreviewView.as_view(),
        name="payroll-schedules-preview",
    ),
    path(SCHEDULE, S.ScheduleDetailView.as_view(), name="payroll-schedule"),
    path(f"{SCHEDULE}/periods", S.SchedulePeriodsView.as_view(), name="payroll-schedule-periods"),
    # Pay runs (N-02-T13; summary, approve, post: N-02-T18).
    path(f"{ORG}runs", R.PayRunListView.as_view(), name="payroll-runs"),
    path(RUN, R.PayRunSummaryView.as_view(), name="payroll-run-summary"),
    path(f"{RUN}/lines", R.PayRunLinesView.as_view(), name="payroll-run-lines"),
    path(f"{RUN}/preflight", R.PayRunPreflightView.as_view(), name="payroll-run-preflight"),
    path(
        f"{RUN}/import-timesheets",
        R.PayRunImportTimesheetsView.as_view(),
        name="payroll-run-import-timesheets",
    ),
    path(f"{RUN}/calculate", R.PayRunCalculateView.as_view(), name="payroll-run-calculate"),
    path(f"{RUN}/submit", R.PayRunSubmitView.as_view(), name="payroll-run-submit"),
    path(f"{RUN}/approve", R.PayRunApproveView.as_view(), name="payroll-run-approve"),
    path(f"{RUN}/send-back", R.PayRunSendBackView.as_view(), name="payroll-run-send-back"),
    path(f"{RUN}/post", R.PayRunPostView.as_view(), name="payroll-run-post"),
    path(f"{RUN}/mark-paid", R.PayRunMarkPaidView.as_view(), name="payroll-run-mark-paid"),
    path(f"{RUN}/reverse", R.PayRunReverseView.as_view(), name="payroll-run-reverse"),
]
