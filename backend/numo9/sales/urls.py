"""Sales routes, under /api/v1/: invoices CRUD and actions (D-03a-T11), email (D-03a-T12),
revisions (D-03b-T16) and the public "View invoice" link at the current revision (D-03b-T23);
quotes CRUD and actions, and the public quote link's endpoints (D-02-T11); recurring invoices
(D-04-T07); payments received and customer credits (D-05-T08); credit notes (D-06-T08); invoice
reminders: schedules, preview, log, an invoice's reminders, pause and dispute (D-07-T09); the
sales overview and the invoices list's bulk actions (D-09-T05)."""

from django.urls import path

from . import (
    api,
    bulk_api,
    credit_notes_api,
    invoices_api,
    overview_api,
    payments_api,
    quotes_api,
    recurring_api,
    reminders_api,
    revisions_api,
)

ORG = "o/<uuid:org>/"
INVOICE = f"{ORG}invoices/<uuid:public_id>"
QUOTE = f"{ORG}quotes/<uuid:public_id>"
PUBLIC_QUOTE = "q/<str:token>"
RECURRING = f"{ORG}recurring-invoices/<uuid:public_id>"
PAYMENT = f"{ORG}payments-received/<uuid:public_id>"
CREDIT = f"{ORG}credits/<uuid:public_id>"
CREDIT_NOTE = f"{ORG}credit-notes/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}invoices", invoices_api.InvoiceListView.as_view(), name="invoices"),
    path(f"{ORG}sales/overview", overview_api.SalesOverviewView.as_view(), name="sales-overview"),
    path(f"{ORG}invoices/bulk", bulk_api.SalesBulkView.as_view(), name="invoices-bulk"),
    path(
        f"{ORG}invoices/bulk/<uuid:job_id>",
        bulk_api.SalesBulkDetailView.as_view(),
        name="invoices-bulk-detail",
    ),
    path(
        f"{ORG}invoices/bulk/<uuid:job_id>/file",
        bulk_api.SalesBulkFileView.as_view(),
        name="invoices-bulk-file",
    ),
    path(
        f"{ORG}invoices/bulk/<uuid:job_id>/results",
        bulk_api.SalesBulkResultsView.as_view(),
        name="invoices-bulk-results",
    ),
    path(INVOICE, invoices_api.InvoiceDetailView.as_view(), name="invoice"),
    path(f"{INVOICE}/preview", invoices_api.InvoicePreviewView.as_view(), name="invoice-preview"),
    path(f"{INVOICE}/approve", invoices_api.InvoiceApproveView.as_view(), name="invoice-approve"),
    path(f"{INVOICE}/void", invoices_api.InvoiceVoidView.as_view(), name="invoice-void"),
    path(f"{INVOICE}/copy", invoices_api.InvoiceCopyView.as_view(), name="invoice-copy"),
    path(
        f"{INVOICE}/reminders",
        reminders_api.InvoiceRemindersView.as_view(),
        name="invoice-reminders",
    ),
    path(
        f"{INVOICE}/reminders/pause",
        reminders_api.InvoiceReminderPauseView.as_view(),
        name="invoice-reminders-pause",
    ),
    path(
        f"{INVOICE}/reminders/send",
        reminders_api.InvoiceReminderSendView.as_view(),
        name="invoice-reminders-send",
    ),
    path(f"{INVOICE}/dispute", reminders_api.InvoiceDisputeView.as_view(), name="invoice-dispute"),
    path(
        f"{ORG}reminders/schedules",
        reminders_api.ScheduleListView.as_view(),
        name="reminder-schedules",
    ),
    path(
        f"{ORG}reminders/schedules/<uuid:public_id>",
        reminders_api.ScheduleDetailView.as_view(),
        name="reminder-schedule",
    ),
    path(f"{ORG}reminders/preview", reminders_api.PreviewView.as_view(), name="reminders-preview"),
    path(f"{ORG}reminders/log", reminders_api.LogView.as_view(), name="reminders-log"),
    path(
        f"{INVOICE}/revisions",
        revisions_api.InvoiceRevisionsView.as_view(),
        name="invoice-revisions",
    ),
    path(
        f"{INVOICE}/revisions/preview",
        revisions_api.InvoiceRevisionPreviewView.as_view(),
        name="invoice-revisions-preview",
    ),
    path(
        f"{INVOICE}/revisions/<int:revision>/diff",
        revisions_api.InvoiceRevisionDiffView.as_view(),
        name="invoice-revision-diff",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/email",
        api.InvoiceEmailView.as_view(),
        name="invoice-email",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/credit",
        api.InvoiceCreditView.as_view(),
        name="invoice-credit",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/credit/override",
        api.InvoiceCreditOverrideView.as_view(),
        name="invoice-credit-override",
    ),
    path(f"{ORG}invoices/<uuid:public_id>/pdf", api.InvoicePdfView.as_view(), name="invoice-pdf"),
    path(
        f"{ORG}recurring-invoices",
        recurring_api.RecurringInvoiceListView.as_view(),
        name="recurring-invoices",
    ),
    path(
        f"{ORG}recurring-invoices/schedule",
        recurring_api.RecurringScheduleView.as_view(),
        name="recurring-invoices-schedule",
    ),
    path(RECURRING, recurring_api.RecurringInvoiceDetailView.as_view(), name="recurring-invoice"),
    path(
        f"{RECURRING}/pause",
        recurring_api.RecurringInvoicePauseView.as_view(),
        name="recurring-invoice-pause",
    ),
    path(
        f"{RECURRING}/resume",
        recurring_api.RecurringInvoiceResumeView.as_view(),
        name="recurring-invoice-resume",
    ),
    path(
        f"{RECURRING}/preview",
        recurring_api.RecurringInvoicePreviewView.as_view(),
        name="recurring-invoice-preview",
    ),
    path(
        f"{RECURRING}/history",
        recurring_api.RecurringInvoiceHistoryView.as_view(),
        name="recurring-invoice-history",
    ),
    path(f"{ORG}credit-notes", credit_notes_api.CreditNoteListView.as_view(), name="credit-notes"),
    path(
        f"{ORG}credit-notes/from-invoice",
        credit_notes_api.CreditNoteFromInvoiceView.as_view(),
        name="credit-notes-from-invoice",
    ),
    path(CREDIT_NOTE, credit_notes_api.CreditNoteDetailView.as_view(), name="credit-note"),
    path(
        f"{CREDIT_NOTE}/preview",
        credit_notes_api.CreditNotePreviewView.as_view(),
        name="credit-note-preview",
    ),
    path(
        f"{CREDIT_NOTE}/approve",
        credit_notes_api.CreditNoteApproveView.as_view(),
        name="credit-note-approve",
    ),
    path(
        f"{CREDIT_NOTE}/invoices",
        credit_notes_api.CreditNoteInvoicesView.as_view(),
        name="credit-note-invoices",
    ),
    path(
        f"{CREDIT_NOTE}/apply",
        credit_notes_api.CreditNoteApplyView.as_view(),
        name="credit-note-apply",
    ),
    path(
        f"{CREDIT_NOTE}/refund",
        credit_notes_api.CreditNoteRefundView.as_view(),
        name="credit-note-refund",
    ),
    path(
        f"{CREDIT_NOTE}/pdf",
        credit_notes_api.CreditNotePdfView.as_view(),
        name="credit-note-pdf",
    ),
    path("invoice-view/<str:token>", api.InvoiceViewLinkView.as_view(), name="invoice-view"),
    path(
        "invoice-view/<str:token>/current",
        revisions_api.PublicInvoiceView.as_view(),
        name="invoice-view-current",
    ),
    path(
        "invoice-view/<str:token>/pdf",
        revisions_api.PublicInvoicePdfView.as_view(),
        name="invoice-view-pdf",
    ),
    path(f"{ORG}quotes", quotes_api.QuoteListView.as_view(), name="quotes"),
    path(QUOTE, quotes_api.QuoteDetailView.as_view(), name="quote"),
    path(f"{QUOTE}/send", quotes_api.QuoteSendView.as_view(), name="quote-send"),
    path(f"{QUOTE}/link", quotes_api.QuoteLinkView.as_view(), name="quote-link"),
    path(f"{QUOTE}/accept", quotes_api.QuoteAcceptView.as_view(), name="quote-accept"),
    path(f"{QUOTE}/decline", quotes_api.QuoteDeclineView.as_view(), name="quote-decline"),
    path(f"{QUOTE}/invoice", quotes_api.QuoteInvoiceView.as_view(), name="quote-invoice"),
    path(f"{QUOTE}/copy", quotes_api.QuoteCopyView.as_view(), name="quote-copy"),
    path(f"{QUOTE}/revise", quotes_api.QuoteReviseView.as_view(), name="quote-revise"),
    path(f"{QUOTE}/pdf", quotes_api.QuotePdfView.as_view(), name="quote-pdf"),
    path(PUBLIC_QUOTE, api.PublicQuoteView.as_view(), name="quote-public"),
    path(
        f"{PUBLIC_QUOTE}/preview",
        quotes_api.PublicQuotePreviewView.as_view(),
        name="quote-public-preview",
    ),
    path(
        f"{PUBLIC_QUOTE}/accept",
        quotes_api.PublicQuoteAcceptView.as_view(),
        name="quote-public-accept",
    ),
    path(
        f"{PUBLIC_QUOTE}/decline",
        quotes_api.PublicQuoteDeclineView.as_view(),
        name="quote-public-decline",
    ),
    path(f"{PUBLIC_QUOTE}/pdf", quotes_api.PublicQuotePdfView.as_view(), name="quote-public-pdf"),
    # ---- payments received and customer credits (D-05-T08) ----
    path(
        f"{ORG}payments-received", payments_api.PaymentListView.as_view(), name="payments-received"
    ),
    path(
        f"{ORG}payments-received/open-invoices",
        payments_api.OpenInvoicesView.as_view(),
        name="payments-received-open-invoices",
    ),
    path(PAYMENT, payments_api.PaymentDetailView.as_view(), name="payment-received"),
    path(
        f"{PAYMENT}/allocate",
        payments_api.PaymentAllocateView.as_view(),
        name="payment-received-allocate",
    ),
    path(
        f"{PAYMENT}/unallocate",
        payments_api.PaymentUnallocateView.as_view(),
        name="payment-received-unallocate",
    ),
    path(
        f"{PAYMENT}/reallocate",
        payments_api.PaymentReallocateView.as_view(),
        name="payment-received-reallocate",
    ),
    path(f"{ORG}credits", payments_api.CreditListView.as_view(), name="customer-credits"),
    path(CREDIT, payments_api.CreditDetailView.as_view(), name="customer-credit"),
    path(
        f"{CREDIT}/invoices",
        payments_api.CreditInvoicesView.as_view(),
        name="customer-credit-invoices",
    ),
    path(f"{CREDIT}/apply", payments_api.CreditApplyView.as_view(), name="customer-credit-apply"),
    path(
        f"{CREDIT}/refund", payments_api.CreditRefundView.as_view(), name="customer-credit-refund"
    ),
]
