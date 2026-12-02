"""Budgets routes (K-04-T05), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
BUDGET = f"{ORG}budgets/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}budgets", api.BudgetListView.as_view(), name="budgets"),
    path(BUDGET, api.BudgetDetailView.as_view(), name="budget"),
    path(f"{BUDGET}/grid", api.BudgetGridView.as_view(), name="budget-grid"),
    path(f"{BUDGET}/fill", api.BudgetFillView.as_view(), name="budget-fill"),
    path(f"{BUDGET}/export", api.BudgetExportView.as_view(), name="budget-export"),
    path(f"{BUDGET}/import", api.BudgetImportView.as_view(), name="budget-import"),
    path(f"{BUDGET}/lines", api.BudgetLinesView.as_view(), name="budget-lines"),
]
