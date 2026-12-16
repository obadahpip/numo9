"""Contacts routes (B-01-T11, T12), under /api/v1/; bulk statement runs (D-07-T09); the payment
terms master (FN-04-T13)."""

from django.urls import path

from . import activity_api, api, receivables_api, statement_runs_api, terms_api

ORG = "o/<uuid:org>/"
C = f"{ORG}contacts/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}contacts", api.ContactListView.as_view(), name="contacts"),
    path(
        f"{ORG}contacts/duplicates", api.ContactDuplicatesView.as_view(), name="contact-duplicates"
    ),
    path(f"{ORG}contacts/merge", api.ContactMergeView.as_view(), name="contacts-merge"),
    path(
        f"{ORG}contacts/merge/preview",
        api.ContactMergePreviewView.as_view(),
        name="contacts-merge-preview",
    ),
    path(f"{ORG}contacts/<uuid:public_id>", api.ContactDetailView.as_view(), name="contact"),
    path(
        f"{ORG}contacts/<uuid:public_id>/archive",
        api.ContactArchiveView.as_view(),
        name="contact-archive",
    ),
    path(
        f"{ORG}contacts/<uuid:public_id>/restore",
        api.ContactRestoreView.as_view(),
        name="contact-restore",
    ),
    # Activity, statements and supplier reconciliation (B-02-T09)
    path(f"{C}/activity", activity_api.ActivityView.as_view(), name="contact-activity"),
    path(f"{C}/statement", activity_api.StatementView.as_view(), name="contact-statement"),
    # Y-02-T23: the mobile contact card's balance owing and overdue (the AR aging row)
    path(
        f"{C}/receivables",
        receivables_api.ContactReceivablesView.as_view(),
        name="contact-receivables",
    ),
    path(
        f"{C}/statement.pdf", activity_api.StatementPdfView.as_view(), name="contact-statement-pdf"
    ),
    path(
        f"{C}/statement/send",
        activity_api.StatementSendView.as_view(),
        name="contact-statement-send",
    ),
    path(f"{C}/statements", activity_api.StatementHistoryView.as_view(), name="contact-statements"),
    path(
        f"{C}/supplier-statements",
        activity_api.SupplierStatementsView.as_view(),
        name="contact-supplier-statements",
    ),
    path(
        f"{C}/supplier-statements/<uuid:statement_id>/reconciliation",
        activity_api.ReconciliationView.as_view(),
        name="contact-reconciliation",
    ),
    path(
        f"{C}/supplier-statements/<uuid:statement_id>/lines/<uuid:line_id>",
        activity_api.ReconciliationLineView.as_view(),
        name="contact-reconciliation-line",
    ),
    # Bulk statement runs (D-07-T09)
    path(
        f"{ORG}statement-runs",
        statement_runs_api.StatementRunListView.as_view(),
        name="statement-runs",
    ),
    path(
        f"{ORG}statement-runs/<uuid:public_id>",
        statement_runs_api.StatementRunDetailView.as_view(),
        name="statement-run",
    ),
    path(
        f"{ORG}statement-runs/<uuid:public_id>/send",
        statement_runs_api.StatementRunSendView.as_view(),
        name="statement-run-send",
    ),
    # FN-04-T13: the payment terms master (terms editor).
    path(f"{ORG}payment-terms", terms_api.PaymentTermListView.as_view(), name="payment-terms"),
    path(
        f"{ORG}payment-terms/<uuid:public_id>",
        terms_api.PaymentTermDetailView.as_view(),
        name="payment-term",
    ),
]
