"""Record of Employment routes, under /api/v1/ (N-09-T08): /o/<org>/payroll/roe/…"""

from django.urls import path

from . import api

BASE = "o/<uuid:org>/payroll/roe/"
ROE = f"{BASE}<uuid:public_id>"

urlpatterns = [
    path(BASE, api.ROEListView.as_view(), name="payroll-roes"),
    path(f"{BASE}prefill", api.ROEPrefillView.as_view(), name="payroll-roe-prefill"),
    path(f"{BASE}reference", api.ROEReferenceView.as_view(), name="payroll-roe-reference"),
    path(f"{BASE}export.xml", api.ROEBulkExportView.as_view(), name="payroll-roe-export-bulk"),
    path(ROE, api.ROEDetailView.as_view(), name="payroll-roe"),
    path(f"{ROE}/pay-periods", api.ROEPayPeriodsView.as_view(), name="payroll-roe-pay-periods"),
    path(f"{ROE}/payments", api.ROEPaymentsView.as_view(), name="payroll-roe-payments"),
    path(f"{ROE}/ready", api.ROEReadyView.as_view(), name="payroll-roe-ready"),
    path(f"{ROE}/draft", api.ROEDraftView.as_view(), name="payroll-roe-draft"),
    path(f"{ROE}/submit", api.ROESubmitView.as_view(), name="payroll-roe-submit"),
    path(f"{ROE}/amend", api.ROEAmendView.as_view(), name="payroll-roe-amend"),
    path(f"{ROE}/summary.pdf", api.ROESummaryView.as_view(), name="payroll-roe-summary"),
    path(f"{ROE}/export.xml", api.ROEExportView.as_view(), name="payroll-roe-export"),
]
