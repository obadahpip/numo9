"""Payroll routes, under /api/v1/: the constants in use (N-01-T06); pay schedules and pay runs
(N-02-T13; summary, approve and post since N-02-T18); pay item types, box codes, employer rates,
employees' pay items and the automobile calculator (N-03-T12); "Explain this deduction" of a run
line (N-04-T24); pay stubs, the register tie-out and the payroll register (N-05-T08)."""

from django.urls import path

from . import (
    api,
    explain_api,
    items_api,
    practice_access_api,
    practice_overview_api,
    runs_api,
    schedules_api,
    stubs_api,
)

ORG = "o/<uuid:org>/payroll/"
RUN = f"{ORG}runs/<uuid:public_id>"
SCHEDULE = f"{ORG}schedules/<uuid:public_id>"
R = runs_api
S = schedules_api
PAY_ITEMS = f"{ORG}workers/<uuid:worker_public_id>/pay-items"
IT = items_api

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
    # "Explain this deduction" (N-04-T24).
    path(
        f"{ORG}runs/<uuid:run_public_id>/lines/<uuid:public_id>/explain",
        explain_api.PayRunLineExplainView.as_view(),
        name="payroll-run-line-explain",
    ),
    # Pay stubs, tie-out and the payroll register (N-05-T08).
    path(f"{RUN}/stubs", stubs_api.RunStubsView.as_view(), name="payroll-run-stubs"),
    path(f"{RUN}/tieout", stubs_api.RunTieOutView.as_view(), name="payroll-run-tieout"),
    path(f"{ORG}stubs/<uuid:public_id>", stubs_api.StubDetailView.as_view(), name="payroll-stub"),
    path(
        f"{ORG}stubs/<uuid:public_id>/pdf",
        stubs_api.StubPdfView.as_view(),
        name="payroll-stub-pdf",
    ),
    path(
        f"{ORG}stubs/<uuid:public_id>/reissue",
        stubs_api.StubReissueView.as_view(),
        name="payroll-stub-reissue",
    ),
    path(f"{ORG}reports/register", stubs_api.RegisterView.as_view(), name="payroll-register"),
    # Earnings, deductions and benefits (N-03-T12).
    path(f"{ORG}item-types", IT.ItemTypeListView.as_view(), name="payroll-item-types"),
    path(
        f"{ORG}item-types/<uuid:public_id>",
        IT.ItemTypeDetailView.as_view(),
        name="payroll-item-type",
    ),
    path(f"{ORG}box-codes", IT.BoxCodeListView.as_view(), name="payroll-box-codes"),
    path(f"{ORG}employer-rates", IT.RateListView.as_view(), name="payroll-employer-rates"),
    path(
        f"{ORG}employer-rates/<uuid:public_id>",
        IT.RateDetailView.as_view(),
        name="payroll-employer-rate",
    ),
    path(PAY_ITEMS, IT.PayItemListView.as_view(), name="payroll-pay-items"),
    path(f"{PAY_ITEMS}/<uuid:public_id>", IT.PayItemDetailView.as_view(), name="payroll-pay-item"),
    path(
        f"{ORG}automobile-benefit",
        IT.AutomobileBenefitView.as_view(),
        name="payroll-automobile-benefit",
    ),
    # The organisation's practice payroll access (N-10-T02).
    path(
        f"{ORG}practice-access",
        practice_access_api.PracticeAccessView.as_view(),
        name="payroll-practice-access",
    ),
    # The practice "Payroll" view across assigned organisations (N-10-T05).
    path(
        "practice/payroll/overview",
        practice_overview_api.PracticePayrollOverviewView.as_view(),
        name="practice-payroll-overview",
    ),
]
