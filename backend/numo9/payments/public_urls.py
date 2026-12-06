"""Public pay-page routes (P-02-T11), under /api/v1/public/ (no sign-in; the link token is the
credential)."""

from django.urls import path

from . import public_api

TOKEN = "pay/<str:token>"  # noqa: S105 - a URL pattern

urlpatterns = [
    path(TOKEN, public_api.PayPageView.as_view(), name="public-pay"),
    path(f"{TOKEN}/intent", public_api.PayIntentView.as_view(), name="public-pay-intent"),
    path(f"{TOKEN}/confirm", public_api.PayConfirmView.as_view(), name="public-pay-confirm"),
    path(f"{TOKEN}/status", public_api.PayStatusView.as_view(), name="public-pay-status"),
    path(f"{TOKEN}/receipt", public_api.PayReceiptView.as_view(), name="public-pay-receipt"),
]
