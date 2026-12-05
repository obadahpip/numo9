"""Payroll routes, under /api/v1/: the constants in use (N-01-T06)."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/payroll/"

urlpatterns = [
    path(f"{ORG}constants", api.PayrollConstantsView.as_view(), name="payroll-constants"),
]
