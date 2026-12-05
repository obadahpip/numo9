"""URLconf of the payment-terms routes alone, for a fast tenant sweep (FN-04-T13)."""

from django.urls import path

from numo9.contacts import terms_api

ORG = "api/v1/o/<uuid:org>/"

urlpatterns = [
    path(f"{ORG}payment-terms", terms_api.PaymentTermListView.as_view()),
    path(f"{ORG}payment-terms/<uuid:public_id>", terms_api.PaymentTermDetailView.as_view()),
]
