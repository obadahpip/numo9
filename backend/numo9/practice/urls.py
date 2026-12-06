"""Practice management API routes, mounted under /api/v1/ (O-01, O-02)."""

from django.urls import path

from . import services_api

urlpatterns = [
    # Service catalogue (O-01-T07).
    path("practice/services", services_api.ServiceListView.as_view(), name="practice-services"),
    path(
        "practice/services/starter",
        services_api.StarterSetView.as_view(),
        name="practice-services-starter",
    ),
    path(
        "practice/services/tax-codes",
        services_api.TaxCodesView.as_view(),
        name="practice-services-tax-codes",
    ),
    path(
        "practice/services/<uuid:service_id>",
        services_api.ServiceDetailView.as_view(),
        name="practice-service",
    ),
    path(
        "practice/services/<uuid:service_id>/archive",
        services_api.ServiceArchiveView.as_view(),
        name="practice-service-archive",
    ),
    path(
        "practice/services/<uuid:service_id>/history",
        services_api.ServiceHistoryView.as_view(),
        name="practice-service-history",
    ),
    path(
        "practice/services/<uuid:service_id>/prices",
        services_api.ServicePriceListView.as_view(),
        name="practice-service-prices",
    ),
    path(
        "practice/services/<uuid:service_id>/prices/<uuid:price_id>",
        services_api.ServicePriceDetailView.as_view(),
        name="practice-service-price",
    ),
    path(
        "practice/service-categories",
        services_api.CategoryListView.as_view(),
        name="practice-service-categories",
    ),
]
