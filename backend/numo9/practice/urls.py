"""Practice management API routes, mounted under /api/v1/ (O-01, O-02, O-03)."""

from django.urls import path

from . import engagements_api, requests_api, services_api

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
    # Engagements (O-02-T11).
    path(
        "practice/engagements",
        engagements_api.EngagementListView.as_view(),
        name="practice-engagements",
    ),
    path(
        "practice/engagements/views",
        engagements_api.EngagementViewListView.as_view(),
        name="practice-engagement-views",
    ),
    path(
        "practice/engagements/views/<uuid:view_id>",
        engagements_api.EngagementViewDetailView.as_view(),
        name="practice-engagement-view",
    ),
    path(
        "practice/engagements/<uuid:engagement_id>",
        engagements_api.EngagementDetailView.as_view(),
        name="practice-engagement",
    ),
    path(
        "practice/engagements/<uuid:engagement_id>/transition",
        engagements_api.EngagementTransitionView.as_view(),
        name="practice-engagement-transition",
    ),
    path(
        "practice/engagements/<uuid:engagement_id>/send-for-signature",
        engagements_api.EngagementSendView.as_view(),
        name="practice-engagement-send",
    ),
    path(
        "practice/engagements/<uuid:engagement_id>/bill",
        engagements_api.EngagementBillView.as_view(),
        name="practice-engagement-bill",
    ),
    # The organisation's signature task (portal, O-02-T07 / T11).
    path(
        "o/<uuid:org>/engagement-letters",
        engagements_api.OrganisationLetterListView.as_view(),
        name="engagement-letters",
    ),
    path(
        "o/<uuid:org>/engagement-letters/<uuid:letter_id>/sign",
        engagements_api.OrganisationLetterSignView.as_view(),
        name="engagement-letter-sign",
    ),
    # The organisation's document requests (portal checklist, O-03-T06).
    path(
        "o/<uuid:org>/document-requests",
        requests_api.OrganisationRequestListView.as_view(),
        name="document-requests-portal",
    ),
    path(
        "o/<uuid:org>/document-requests/<uuid:request_id>",
        requests_api.OrganisationRequestDetailView.as_view(),
        name="document-request-portal",
    ),
    path(
        "o/<uuid:org>/document-requests/<uuid:request_id>/items/<uuid:item_id>/upload",
        requests_api.OrganisationItemUploadView.as_view(),
        name="document-request-portal-upload",
    ),
    path(
        "o/<uuid:org>/document-requests/<uuid:request_id>/items/<uuid:item_id>/not-applicable",
        requests_api.OrganisationItemNotApplicableView.as_view(),
        name="document-request-portal-na",
    ),
]
