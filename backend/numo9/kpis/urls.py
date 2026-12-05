"""Management KPI routes (H-13), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
KPIS = f"{ORG}analytics/kpis"

urlpatterns = [
    path(KPIS, api.KpiGridView.as_view(), name="kpis-grid"),
    path(f"{KPIS}/export", api.KpiExportView.as_view(), name="kpis-export"),
    path(f"{KPIS}/cost-accounts", api.CostAccountsView.as_view(), name="kpis-cost-accounts"),
    path(f"{KPIS}/<str:key>/detail", api.KpiDetailView.as_view(), name="kpis-detail"),
    path(f"{KPIS}/<str:key>/export", api.KpiDetailExportView.as_view(), name="kpis-detail-export"),
    path(f"{KPIS}/<str:key>/threshold", api.KpiThresholdView.as_view(), name="kpis-threshold"),
]
