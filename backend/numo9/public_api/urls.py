"""Routes of the public API, mounted at ``/api/public/v1/`` (namespace ``public_api``)."""

from django.urls import path, re_path

from . import views
from .resources import (
    accounts,
    attachments,
    banking,
    bills,
    contacts,
    credit_notes,
    exports,
    invoices,
    items,
    journals,
    organisation,
    payments,
    payroll,
    reports,
    stock,
    tax_codes,
    tax_payments,
    tracking,
)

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
    path("bills", bills.BillList.as_view(), name="bills"),
    path("bills/<uuid:public_id>", bills.BillDetail.as_view(), name="bill"),
    path("bills/<uuid:public_id>/approve", bills.BillApprove.as_view(), name="bill-approve"),
    path("payments", payments.PaymentList.as_view(), name="payments"),
    path("payments/<uuid:public_id>", payments.PaymentDetail.as_view(), name="payment"),
    path(
        "payments/<uuid:public_id>/allocate",
        payments.PaymentAllocate.as_view(),
        name="payment-allocate",
    ),
    path(
        "payments/<uuid:public_id>/unallocate",
        payments.PaymentUnallocate.as_view(),
        name="payment-unallocate",
    ),
    path("credit-notes", credit_notes.CreditNoteList.as_view(), name="credit-notes"),
    path(
        "credit-notes/<uuid:public_id>", credit_notes.CreditNoteDetail.as_view(), name="credit-note"
    ),
    path("journals", journals.JournalList.as_view(), name="journals"),
    path("journals/<uuid:public_id>", journals.JournalDetail.as_view(), name="journal"),
    path("bank-transactions", banking.BankTransactionList.as_view(), name="bank-transactions"),
    path(
        "bank-transactions/<uuid:public_id>",
        banking.BankTransactionDetail.as_view(),
        name="bank-transaction",
    ),
    path("bank-accounts", banking.BankAccountList.as_view(), name="bank-accounts"),
    path(
        "bank-accounts/<uuid:public_id>/statement-lines",
        banking.StatementLinesImport.as_view(),
        name="bank-statement-lines",
    ),
    path("tax-payments", tax_payments.TaxPaymentList.as_view(), name="tax-payments"),
    path("pay-runs", payroll.PayRunList.as_view(), name="pay-runs"),
    path("pay-runs/<uuid:public_id>", payroll.PayRunDetail.as_view(), name="pay-run"),
    path("stock-levels", stock.StockLevelList.as_view(), name="stock-levels"),
    path("attachments", attachments.AttachmentUpload.as_view(), name="attachments"),
    path("exports/ledger", exports.LedgerExportCreate.as_view(), name="ledger-exports"),
    path(
        "exports/ledger/<uuid:public_id>",
        exports.LedgerExportDetail.as_view(),
        name="ledger-export",
    ),
    path(
        "exports/download/<str:token>",
        exports.LedgerExportDownload.as_view(),
        name="ledger-export-download",
    ),
    path("reports/<str:report>", reports.ReportView.as_view(), name="report"),
    path("items", items.ItemList.as_view(), name="items"),
    path("items/<uuid:public_id>", items.ItemDetail.as_view(), name="item"),
    path(
        "contacts/external/<str:external_id>",
        contacts.ContactUpsert.as_view(),
        name="contact-upsert",
    ),
    # Last: every other path under the prefix answers the problem+json 404.
    # [\s\S]: also paths with a newline or other control characters (contract fuzzing, T31).
    re_path(r"^(?P<rest>[\s\S]*)$", views.NotFoundView.as_view(), name="not-found"),
]
