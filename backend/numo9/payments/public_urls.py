"""Public pay-page routes (P-02-T11), under /api/v1/public/ (no sign-in; the link token is the
credential)."""

from django.urls import path

from . import mandate_public_api, public_api, statement_public_api

TOKEN = "pay/<str:token>"  # noqa: S105 - a URL pattern
STATEMENT = "statement-pay/<str:token>"
MANDATE = "mandate/<str:token>"

urlpatterns = [
    path(TOKEN, public_api.PayPageView.as_view(), name="public-pay"),
    path(f"{TOKEN}/intent", public_api.PayIntentView.as_view(), name="public-pay-intent"),
    path(f"{TOKEN}/confirm", public_api.PayConfirmView.as_view(), name="public-pay-confirm"),
    path(f"{TOKEN}/status", public_api.PayStatusView.as_view(), name="public-pay-status"),
    path(f"{TOKEN}/receipt", public_api.PayReceiptView.as_view(), name="public-pay-receipt"),
    # A contact's statement pay link (D-08-T07): open invoices, oldest due first.
    path(
        STATEMENT,
        statement_public_api.StatementPayPageView.as_view(),
        name="public-statement-pay",
    ),
    path(
        f"{STATEMENT}/intent",
        statement_public_api.StatementPayIntentView.as_view(),
        name="public-statement-pay-intent",
    ),
    path(
        f"{STATEMENT}/confirm",
        statement_public_api.StatementPayConfirmView.as_view(),
        name="public-statement-pay-confirm",
    ),
    path(
        f"{STATEMENT}/status",
        statement_public_api.StatementPayStatusView.as_view(),
        name="public-statement-pay-status",
    ),
    path(
        f"{STATEMENT}/receipt",
        statement_public_api.StatementPayReceiptView.as_view(),
        name="public-statement-pay-receipt",
    ),
    # A customer's pre-authorized debit / card mandate setup (P-04-T04).
    path(MANDATE, mandate_public_api.MandatePageView.as_view(), name="public-mandate"),
    path(
        f"{MANDATE}/setup",
        mandate_public_api.MandateSetupView.as_view(),
        name="public-mandate-setup",
    ),
    path(
        f"{MANDATE}/status",
        mandate_public_api.MandateStatusView.as_view(),
        name="public-mandate-status",
    ),
]
