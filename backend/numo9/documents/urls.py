"""Document calculation routes (D-01-T09), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(
        f"{ORG}documents/sales/calculate",
        api.SalesCalculateView.as_view(),
        name="documents-sales-calculate",
    ),
    path(
        f"{ORG}documents/sales/posting-preview",
        api.SalesPreviewView.as_view(),
        name="documents-sales-posting-preview",
    ),
    path(
        f"{ORG}documents/purchases/calculate",
        api.PurchaseCalculateView.as_view(),
        name="documents-purchases-calculate",
    ),
    path(
        f"{ORG}documents/purchases/posting-preview",
        api.PurchasePreviewView.as_view(),
        name="documents-purchases-posting-preview",
    ),
    # Early-payment discounts captured and missed (E-07-T08).
    path(
        f"{ORG}documents/purchases/early-payment-discounts",
        api.PurchaseDiscountReportView.as_view(),
        name="documents-purchases-discounts",
    ),
    path(
        f"{ORG}documents/sales/early-payment-discounts",
        api.SalesDiscountReportView.as_view(),
        name="documents-sales-discounts",
    ),
]
