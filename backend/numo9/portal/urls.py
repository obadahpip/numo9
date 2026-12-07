"""Client portal routes, mounted under /api/v1/ (O-05)."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/portal/"

urlpatterns = [
    # The portal's organisation switcher (O-05-T02): the person's own memberships.
    path(
        "me/portal-organisations",
        api.MyPortalOrganisationsView.as_view(),
        name="me-portal-organisations",
    ),
    path(f"{ORG}session", api.PortalSessionView.as_view(), name="portal-session"),
    path(f"{ORG}home", api.PortalHomeView.as_view(), name="portal-home"),
    path(f"{ORG}invoices", api.PortalInvoiceListView.as_view(), name="portal-invoices"),
    path(f"{ORG}taxes", api.PortalTaxesView.as_view(), name="portal-taxes"),
    path(f"{ORG}loans", api.PortalLoansView.as_view(), name="portal-loans"),
    path(f"{ORG}account", api.PortalAccountView.as_view(), name="portal-account"),
    path(
        f"{ORG}invoices/<uuid:public_id>",
        api.PortalInvoiceDetailView.as_view(),
        name="portal-invoice",
    ),
]
