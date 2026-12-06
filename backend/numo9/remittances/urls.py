"""Remittance routes, under /api/v1/ (N-07-T12): /o/<org>/payroll/remittances/…"""

from django.urls import path

from . import api

BASE = "o/<uuid:org>/payroll/remittances/"

urlpatterns = [
    path(BASE, api.RemittanceListView.as_view(), name="payroll-remittances"),
    path(f"{BASE}profiles", api.RemitterProfileView.as_view(), name="payroll-remitter-profiles"),
    path(f"{BASE}<uuid:public_id>", api.RemittanceDetailView.as_view(), name="payroll-remittance"),
    path(
        f"{BASE}<uuid:public_id>/payments",
        api.RemittancePaymentView.as_view(),
        name="payroll-remittance-payments",
    ),
]
