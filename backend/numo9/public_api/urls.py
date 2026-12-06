"""Routes of the public API, mounted at ``/api/public/v1/`` (namespace ``public_api``)."""

from django.urls import path, re_path

from . import views
from .resources import accounts, contacts, invoices, items, organisation, tax_codes, tracking

app_name = "public_api"

urlpatterns = [
    path("", views.ApiRootView.as_view(), name="root"),
    path("openapi.json", views.OpenApiView.as_view(), name="openapi"),
    path("credential", views.CredentialView.as_view(), name="credential"),
    # Resources (T12 …)
    path("organisation", organisation.OrganisationView.as_view(), name="organisation"),
    path("accounts", accounts.AccountList.as_view(), name="accounts"),
    path("accounts/<uuid:public_id>", accounts.AccountDetail.as_view(), name="account"),
    path("tax-codes", tax_codes.TaxCodeList.as_view(), name="tax-codes"),
    path("tax-codes/<uuid:public_id>", tax_codes.TaxCodeDetail.as_view(), name="tax-code"),
    path("tracking", tracking.TrackingView.as_view(), name="tracking"),
    path("contacts", contacts.ContactList.as_view(), name="contacts"),
    path("contacts/<uuid:public_id>", contacts.ContactDetail.as_view(), name="contact"),
    path("invoices", invoices.InvoiceList.as_view(), name="invoices"),
    path("invoices/<uuid:public_id>", invoices.InvoiceDetail.as_view(), name="invoice"),
    path(
        "invoices/<uuid:public_id>/revisions",
        invoices.InvoiceRevisions.as_view(),
        name="invoice-revisions",
    ),
    path(
        "invoices/<uuid:public_id>/approve",
        invoices.InvoiceApprove.as_view(),
        name="invoice-approve",
    ),
    path("invoices/<uuid:public_id>/void", invoices.InvoiceVoid.as_view(), name="invoice-void"),
    path("items", items.ItemList.as_view(), name="items"),
    path("items/<uuid:public_id>", items.ItemDetail.as_view(), name="item"),
    path(
        "contacts/external/<str:external_id>",
        contacts.ContactUpsert.as_view(),
        name="contact-upsert",
    ),
    # Last: every other path under the prefix answers the problem+json 404.
    re_path(r"^(?P<rest>.*)$", views.NotFoundView.as_view(), name="not-found"),
]
