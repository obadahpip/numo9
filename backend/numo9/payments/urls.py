"""Online-payments routes (P-01), under /api/v1/."""

from django.urls import path

from . import api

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
]
