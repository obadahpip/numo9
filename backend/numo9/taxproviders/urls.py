"""Tax-payment provider routes, under /api/v1/ (P-06): the provider webhook (T14), the route
settings and its connection test (T15, /o/<org>/tax-payments/route)."""

from django.urls import path

from . import api

ROUTE = "o/<uuid:org>/tax-payments/route"

urlpatterns = [
    path(ROUTE, api.RouteView.as_view(), name="taxpayments-route"),
    path(f"{ROUTE}/test", api.RouteTestView.as_view(), name="taxpayments-route-test"),
    path(
        "taxpayments/providers/<slug:provider_key>/webhook",
        api.ProviderWebhookView.as_view(),
        name="taxproviders-webhook",
    ),
]
