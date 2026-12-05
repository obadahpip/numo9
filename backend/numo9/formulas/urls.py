"""Formula Registry routes (H-11-T11), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
ONE = f"{ORG}formulas/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}formulas", api.FormulaListView.as_view(), name="formulas"),
    path(f"{ORG}formulas/check", api.FormulaCheckView.as_view(), name="formula-check"),
    path(ONE, api.FormulaDetailView.as_view(), name="formula"),
    path(f"{ONE}/approve", api.FormulaApproveView.as_view(), name="formula-approve"),
    path(f"{ONE}/retire", api.FormulaRetireView.as_view(), name="formula-retire"),
    path(f"{ONE}/test", api.FormulaTestView.as_view(), name="formula-test"),
]
