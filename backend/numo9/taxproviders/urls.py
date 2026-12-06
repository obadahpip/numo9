"""Tax-payment provider routes, under /api/v1/ (P-06): the provider webhook (T14)."""

from django.urls import path

from . import api

urlpatterns = [
    path(
        "taxpayments/providers/<slug:provider_key>/webhook",
        api.ProviderWebhookView.as_view(),
        name="taxproviders-webhook",
    ),
]
