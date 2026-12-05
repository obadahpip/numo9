"""Finance routes, under /api/v1/: the loan register (FN-01-T11), its amortisation schedule
(FN-02-T14), automatic posting (FN-03-T13), the credit-terms accounts (FN-04-T11) and the
credit-terms interest endpoints (FN-04-T12) and the tax-adjustment suggestion of the finance
reports (FN-05-T11)."""

from django.urls import path

from . import api, credit_terms_api, posting_api, reports_api, schedule_api

ORG = "o/<uuid:org>/finance/"
LOAN = f"{ORG}loans/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}loans", api.LoanListView.as_view(), name="finance-loans"),
    path(
        f"{ORG}loans/account-preview",
        api.LoanAccountPreviewView.as_view(),
        name="finance-loans-account-preview",
    ),
    path(LOAN, api.LoanDetailView.as_view(), name="finance-loan"),
    path(f"{LOAN}/accounts", api.LoanAccountsView.as_view(), name="finance-loan-accounts"),
    path(f"{LOAN}/activate", api.LoanActivateView.as_view(), name="finance-loan-activate"),
    path(f"{LOAN}/status", api.LoanStatusView.as_view(), name="finance-loan-status"),
    path(f"{LOAN}/archive", api.LoanArchiveView.as_view(), name="finance-loan-archive"),
    path(f"{LOAN}/restore", api.LoanRestoreView.as_view(), name="finance-loan-restore"),
    path(
        f"{LOAN}/disbursement",
        api.LoanDisbursementView.as_view(),
        name="finance-loan-disbursement",
    ),
    path(
        f"{LOAN}/opening-balance",
        api.LoanOpeningView.as_view(),
        name="finance-loan-opening-balance",
    ),
    path(f"{LOAN}/events", api.LoanEventsView.as_view(), name="finance-loan-events"),
    path(f"{LOAN}/documents", api.LoanDocumentsView.as_view(), name="finance-loan-documents"),
    path(
        f"{LOAN}/documents/<uuid:attachment_id>",
        api.LoanDocumentDetailView.as_view(),
        name="finance-loan-document",
    ),
    path(f"{LOAN}/schedule", schedule_api.LoanScheduleView.as_view(), name="finance-loan-schedule"),
    path(
        f"{LOAN}/schedule/versions",
        schedule_api.LoanScheduleVersionsView.as_view(),
        name="finance-loan-schedule-versions",
    ),
    path(
        f"{LOAN}/schedule/export",
        schedule_api.LoanScheduleExportView.as_view(),
        name="finance-loan-schedule-export",
    ),
    path(
        f"{LOAN}/recalculate/preview",
        schedule_api.LoanRecalculatePreviewView.as_view(),
        name="finance-loan-recalculate-preview",
    ),
    path(
        f"{LOAN}/recalculate",
        schedule_api.LoanRecalculateView.as_view(),
        name="finance-loan-recalculate",
    ),
    path(f"{LOAN}/what-if", schedule_api.LoanWhatIfView.as_view(), name="finance-loan-what-if"),
    # Automatic loan posting (FN-03-T13).
    path(f"{LOAN}/postings", posting_api.LoanPostingsView.as_view(), name="finance-loan-postings"),
    path(
        f"{LOAN}/posting-settings",
        posting_api.LoanPostingSettingsView.as_view(),
        name="finance-loan-posting-settings",
    ),
    path(
        f"{LOAN}/post-line", posting_api.LoanPostLineView.as_view(), name="finance-loan-post-line"
    ),
    path(
        f"{LOAN}/bank-suggestions",
        posting_api.LoanBankSuggestionsView.as_view(),
        name="finance-loan-bank-suggestions",
    ),
    path(
        f"{LOAN}/confirm-bank-match",
        posting_api.LoanConfirmBankMatchView.as_view(),
        name="finance-loan-confirm-bank-match",
    ),
    path(
        f"{LOAN}/statement-match",
        posting_api.LoanStatementMatchView.as_view(),
        name="finance-loan-statement-match",
    ),
    path(
        f"{LOAN}/statement-interest",
        posting_api.LoanStatementInterestView.as_view(),
        name="finance-loan-statement-interest",
    ),
    path(
        f"{ORG}bank-suggestions",
        posting_api.BankLineSuggestionsView.as_view(),
        name="finance-bank-suggestions",
    ),
    path(f"{ORG}settings", posting_api.FinanceSettingsView.as_view(), name="finance-settings"),
    # FN-04-T11: the credit-terms accounts (Finance settings).
    path(
        f"{ORG}credit-terms/accounts",
        credit_terms_api.CreditTermsAccountsView.as_view(),
        name="finance-credit-terms-accounts",
    ),
    # FN-04-T12: interest run, analytics, cost of forgoing, supplier interest.
    path(
        f"{ORG}terms-interest/runs/preview",
        credit_terms_api.InterestRunPreviewView.as_view(),
        name="finance-interest-run-preview",
    ),
    path(
        f"{ORG}terms-interest/runs",
        credit_terms_api.InterestRunsView.as_view(),
        name="finance-interest-runs",
    ),
    path(
        f"{ORG}terms-interest/charged",
        credit_terms_api.InterestChargedView.as_view(),
        name="finance-interest-charged",
    ),
    path(
        f"{ORG}discounts/analytics",
        credit_terms_api.DiscountAnalyticsView.as_view(),
        name="finance-discount-analytics",
    ),
    path(
        f"{ORG}credit-terms/export",
        credit_terms_api.CreditTermsExportView.as_view(),
        name="finance-credit-terms-export",
    ),
    path(
        f"{ORG}bills/<uuid:public_id>/cost-of-forgoing",
        credit_terms_api.BillCostOfForgoingView.as_view(),
        name="finance-bill-cost-of-forgoing",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/interest-accrued",
        credit_terms_api.InvoiceInterestAccruedView.as_view(),
        name="finance-invoice-interest-accrued",
    ),
    path(
        f"{ORG}supplier-interest",
        credit_terms_api.SupplierInterestView.as_view(),
        name="finance-supplier-interest",
    ),
    path(
        f"{ORG}supplier-interest/from-statement",
        credit_terms_api.SupplierInterestFromStatementView.as_view(),
        name="finance-supplier-interest-from-statement",
    ),
    path(
        f"{ORG}supplier-interest/accrual/preview",
        credit_terms_api.SupplierAccrualPreviewView.as_view(),
        name="finance-supplier-interest-accrual-preview",
    ),
    path(
        f"{ORG}supplier-interest/accrual",
        credit_terms_api.SupplierAccrualView.as_view(),
        name="finance-supplier-interest-accrual",
    ),
    path(
        f"{ORG}tax-adjustments/penalty-interest",
        reports_api.PenaltyInterestAdjustmentView.as_view(),
        name="finance-tax-adjustment-penalty-interest",
    ),
]
