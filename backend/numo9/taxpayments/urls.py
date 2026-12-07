"""Tax-payment routes, under /api/v1/o/<org>/tax-payments/ (G-09-T27): obligations, payments and
their actions. The route settings (/tax-payments/route) are P-06's (numo9.taxproviders.urls)."""

from django.urls import path

from . import api

BASE = "o/<uuid:org>/tax-payments"
OBLIGATION = f"{BASE}/obligations/<uuid:public_id>"
PAYMENT = f"{BASE}/payments/<uuid:public_id>"

urlpatterns = [
    path(f"{BASE}/obligations/", api.ObligationListView.as_view(), name="taxpayments-obligations"),
    path(OBLIGATION, api.ObligationDetailView.as_view(), name="taxpayments-obligation"),
    path(f"{OBLIGATION}/record", api.ObligationRecordView.as_view(), name="taxpayments-record"),
    path(f"{BASE}/payments/", api.PaymentListView.as_view(), name="taxpayments-payments"),
    path(PAYMENT, api.PaymentDetailView.as_view(), name="taxpayments-payment"),
    path(f"{PAYMENT}/status", api.PaymentStatusView.as_view(), name="taxpayments-status"),
    path(f"{PAYMENT}/approve", api.PaymentApproveView.as_view(), name="taxpayments-approve"),
    path(f"{PAYMENT}/cancel", api.PaymentCancelView.as_view(), name="taxpayments-cancel"),
    path(f"{PAYMENT}/send", api.PaymentSendView.as_view(), name="taxpayments-send"),
    path(f"{PAYMENT}/retry", api.PaymentRetryView.as_view(), name="taxpayments-retry"),
    path(f"{PAYMENT}/bank-file", api.PaymentBankFileView.as_view(), name="taxpayments-bank-file"),
    path(
        f"{PAYMENT}/bank-confirm",
        api.PaymentBankConfirmView.as_view(),
        name="taxpayments-bank-confirm",
    ),
]
