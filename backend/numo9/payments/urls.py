"""Online-payments routes (P-01), under /api/v1/."""

from django.urls import path

from . import api, invoice_api, practice_api

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(f"{ORG}payments/gateway", api.GatewayView.as_view(), name="payments-gateway"),
    path(f"{ORG}payments/health", api.HealthView.as_view(), name="payments-health"),
    path(f"{ORG}payments/gateway/connect", api.ConnectView.as_view(), name="payments-connect"),
    path(
        f"{ORG}payments/gateway/connect-standard",
        api.ConnectStandardView.as_view(),
        name="payments-connect-standard",
    ),
    path(
        f"{ORG}payments/gateway/onboarding-link",
        api.OnboardingLinkView.as_view(),
        name="payments-onboarding-link",
    ),
    path(f"{ORG}payments/gateway/refresh", api.RefreshView.as_view(), name="payments-refresh"),
    path(
        f"{ORG}payments/gateway/dashboard", api.DashboardView.as_view(), name="payments-dashboard"
    ),
    path(f"{ORG}payments/gateway/methods", api.MethodsView.as_view(), name="payments-methods"),
    path(f"{ORG}payments/gateway/mapping", api.MappingView.as_view(), name="payments-mapping"),
    path(
        f"{ORG}payments/gateway/disconnect",
        api.DisconnectView.as_view(),
        name="payments-disconnect",
    ),
    # Online payments and pay links of an invoice (P-02-T15).
    path(
        f"{ORG}invoices/<uuid:public_id>/online-payments",
        invoice_api.OnlinePaymentsView.as_view(),
        name="invoice-online-payments",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/online-payments/links",
        invoice_api.PayLinksView.as_view(),
        name="invoice-pay-links",
    ),
    path(
        f"{ORG}invoices/<uuid:invoice_public_id>/online-payments/links/<uuid:public_id>/<str:action>",
        invoice_api.PayLinkActionView.as_view(),
        name="invoice-pay-link-action",
    ),
    # A practice's own Stripe account (P-01-T17), for P-03 service sales.
    path(
        "practice/payments/gateway",
        practice_api.PracticeGatewayView.as_view(),
        name="practice-payments-gateway",
    ),
    path(
        "practice/payments/gateway/connect",
        practice_api.PracticeConnectView.as_view(),
        name="practice-payments-connect",
    ),
    path(
        "practice/payments/gateway/onboarding-link",
        practice_api.PracticeOnboardingLinkView.as_view(),
        name="practice-payments-onboarding-link",
    ),
    path(
        "practice/payments/gateway/refresh",
        practice_api.PracticeRefreshView.as_view(),
        name="practice-payments-refresh",
    ),
]
