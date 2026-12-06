"""Statutory holiday routes (N-13-T10), under /api/v1/: the organisation's calendar and its own
holidays, the stat-pay rules, and the pay run's "Statutory holidays in this period" panel."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/payroll/"
RUN = f"{ORG}runs/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}holidays", api.CalendarView.as_view(), name="payroll-holidays"),
    path(f"{ORG}holidays/changes", api.ChangeListView.as_view(), name="payroll-holiday-changes"),
    path(
        f"{ORG}holidays/changes/<uuid:public_id>",
        api.ChangeDetailView.as_view(),
        name="payroll-holiday-change",
    ),
    path(
        f"{ORG}holidays/stat-pay-rules",
        api.StatPayRuleListView.as_view(),
        name="payroll-stat-pay-rules",
    ),
    path(f"{RUN}/stat-holidays", api.RunPanelView.as_view(), name="payroll-run-stat-holidays"),
    path(
        f"{RUN}/stat-holidays/attendance",
        api.RunAttendanceView.as_view(),
        name="payroll-run-stat-holiday-attendance",
    ),
]
