"""Leave routes (M-03-T10), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/leave/"
REQUEST = f"{ORG}requests/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}policies", api.PolicyListView.as_view(), name="leave-policies"),
    path(f"{ORG}policies/<uuid:public_id>", api.PolicyDetailView.as_view(), name="leave-policy"),
    path(f"{ORG}requests", api.RequestListView.as_view(), name="leave-requests"),
    path(f"{ORG}requests/preview", api.PreviewView.as_view(), name="leave-request-preview"),
    path(f"{ORG}requests/decisions", api.BulkDecisionView.as_view(), name="leave-decisions"),
    path(REQUEST, api.RequestDetailView.as_view(), name="leave-request"),
    path(f"{REQUEST}/status", api.RequestStatusView.as_view(), name="leave-request-status"),
    path(f"{REQUEST}/decision", api.RequestDecisionView.as_view(), name="leave-request-decision"),
    path(f"{ORG}inbox", api.InboxView.as_view(), name="leave-inbox"),
    path(f"{ORG}balances", api.BalanceListView.as_view(), name="leave-balances"),
    path(f"{ORG}balances/statement", api.StatementView.as_view(), name="leave-statement"),
    path(f"{ORG}adjustments", api.AdjustmentView.as_view(), name="leave-adjustments"),
    path(f"{ORG}calendar", api.CalendarView.as_view(), name="leave-calendar"),
]
