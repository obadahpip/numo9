"""Management KPI routes (H-13), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
KPIS = f"{ORG}analytics/kpis"

urlpatterns = [
    path(f"{KPIS}/cost-accounts", api.CostAccountsView.as_view(), name="kpis-cost-accounts"),
]
