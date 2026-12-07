"""Client portal routes, mounted under /api/v1/ (O-05)."""

from django.urls import path

from . import api, approvals_api, messages_api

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
    path(f"{ORG}view-as", api.PortalViewAsView.as_view(), name="portal-view-as"),
    path(f"{ORG}language", api.PortalLanguageView.as_view(), name="portal-language"),
    path(f"{ORG}invoices", api.PortalInvoiceListView.as_view(), name="portal-invoices"),
    path(f"{ORG}taxes", api.PortalTaxesView.as_view(), name="portal-taxes"),
    path(f"{ORG}loans", api.PortalLoansView.as_view(), name="portal-loans"),
    path(f"{ORG}account", api.PortalAccountView.as_view(), name="portal-account"),
    path(f"{ORG}notifications", api.PortalNotificationsView.as_view(), name="portal-notifications"),
    # Signatures (O-05-T12).
    path(f"{ORG}signatures", api.PortalSignatureListView.as_view(), name="portal-signatures"),
    path(
        f"{ORG}signatures/<uuid:public_id>",
        api.PortalSignatureView.as_view(),
        name="portal-signature",
    ),
    path(
        f"{ORG}signatures/<uuid:public_id>/sign",
        api.PortalSignView.as_view(),
        name="portal-signature-sign",
    ),
    # Approvals inbox (O-05-T11).
    path(
        f"{ORG}approvals", approvals_api.PortalApprovalListView.as_view(), name="portal-approvals"
    ),
    path(
        f"{ORG}approvals/<slug:kind>/<uuid:public_id>/approve",
        approvals_api.PortalApproveView.as_view(),
        name="portal-approval-approve",
    ),
    path(
        f"{ORG}approvals/<slug:kind>/<uuid:public_id>/reject",
        approvals_api.PortalRejectView.as_view(),
        name="portal-approval-reject",
    ),
    # Messages (O-05-T10).
    path(f"{ORG}threads", messages_api.PortalThreadListView.as_view(), name="portal-threads"),
    path(
        f"{ORG}threads/<uuid:public_id>",
        messages_api.PortalThreadDetailView.as_view(),
        name="portal-thread",
    ),
    path(
        f"{ORG}threads/<uuid:public_id>/messages",
        messages_api.PortalThreadMessagesView.as_view(),
        name="portal-thread-messages",
    ),
    path(
        "practice/portal-threads",
        messages_api.PracticeThreadListView.as_view(),
        name="practice-portal-threads",
    ),
    path(
        "practice/portal-threads/<uuid:public_id>",
        messages_api.PracticeThreadDetailView.as_view(),
        name="practice-portal-thread",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>",
        api.PortalInvoiceDetailView.as_view(),
        name="portal-invoice",
    ),
]
