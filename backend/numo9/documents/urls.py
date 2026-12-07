"""Document calculation routes (D-01-T09), under /api/v1/."""

from django.urls import path

from . import api, issued_api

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
    # X-02-T25: the LanguageChip — the document's language and "Change for this document".
    path(
        f"{ORG}documents/sales/<str:kind>/<uuid:public_id>/language",
        issued_api.SalesLanguageView.as_view(),
        name="documents-sales-language",
    ),
    path(
        f"{ORG}documents/purchases/<str:kind>/<uuid:public_id>/language",
        issued_api.PurchaseLanguageView.as_view(),
        name="documents-purchases-language",
    ),
    # X-02-T24: issue language and "Regenerate in other language" renditions.
    path(
        f"{ORG}documents/sales/<str:kind>/<uuid:public_id>/renditions",
        issued_api.SalesRenditionsView.as_view(),
        name="documents-sales-renditions",
    ),
    path(
        f"{ORG}documents/sales/<str:kind>/<uuid:public_id>/regenerate",
        issued_api.SalesRegenerateView.as_view(),
        name="documents-sales-regenerate",
    ),
    path(
        f"{ORG}documents/sales/<str:kind>/<uuid:public_id>/renditions/<int:n>/pdf",
        issued_api.SalesRenditionPdfView.as_view(),
        name="documents-sales-rendition-pdf",
    ),
    path(
        f"{ORG}documents/purchases/<str:kind>/<uuid:public_id>/renditions",
        issued_api.PurchaseRenditionsView.as_view(),
        name="documents-purchases-renditions",
    ),
    path(
        f"{ORG}documents/purchases/<str:kind>/<uuid:public_id>/regenerate",
        issued_api.PurchaseRegenerateView.as_view(),
        name="documents-purchases-regenerate",
    ),
    path(
        f"{ORG}documents/purchases/<str:kind>/<uuid:public_id>/renditions/<int:n>/pdf",
        issued_api.PurchaseRenditionPdfView.as_view(),
        name="documents-purchases-rendition-pdf",
    ),
    path(
        f"{ORG}documents/templates/preview",
        issued_api.TemplatePreviewView.as_view(),
        name="documents-template-preview",
    ),
]
