"""Purchases routes (E-01 purchase orders and receipts, E-02 bills and the purchases overview,
E-03 recurring bills and supplier credits, E-04 expense claims, E-06 batch payments and cheques),
under /api/v1/."""

from django.urls import path

from . import api, expense_api, payments_api, po_api, recurring_api, supplier_credits_api

ORG = "o/<uuid:org>/"
PO = f"{ORG}purchase-orders/<uuid:public_id>"
GRN = f"{ORG}receipts/<uuid:public_id>"
BILL = f"{ORG}bills/<uuid:public_id>"
CLAIMS = f"{ORG}expense-claims"
CLAIM = f"{CLAIMS}/<uuid:public_id>"
RECURRING = f"{ORG}recurring-bills/<uuid:public_id>"
CREDIT = f"{ORG}supplier-credits/<uuid:public_id>"
BATCHES = f"{ORG}payment-batches"
BATCH = f"{BATCHES}/<uuid:public_id>"
CHEQUES = f"{ORG}cheques"
CHEQUE = f"{CHEQUES}/<uuid:public_id>"
P = payments_api

urlpatterns = [
    path(f"{ORG}purchase-orders", po_api.PurchaseOrderListView.as_view(), name="purchase-orders"),
    path(
        f"{ORG}purchase-orders/approval-limit",
        po_api.ApprovalLimitView.as_view(),
        name="purchase-order-approval-limit",
    ),
    path(PO, po_api.PurchaseOrderDetailView.as_view(), name="purchase-order"),
    path(f"{PO}/submit", po_api.PurchaseOrderSubmitView.as_view(), name="purchase-order-submit"),
    path(f"{PO}/approve", po_api.PurchaseOrderApproveView.as_view(), name="purchase-order-approve"),
    path(f"{PO}/cancel", po_api.PurchaseOrderCancelView.as_view(), name="purchase-order-cancel"),
    path(f"{PO}/close", po_api.PurchaseOrderCloseView.as_view(), name="purchase-order-close"),
    path(f"{PO}/match", po_api.PurchaseOrderMatchView.as_view(), name="purchase-order-match"),
    path(f"{PO}/pdf", po_api.PurchaseOrderPdfView.as_view(), name="purchase-order-pdf"),
    path(f"{PO}/send", po_api.PurchaseOrderSendView.as_view(), name="purchase-order-send"),
    path(f"{ORG}receipts", po_api.ReceiptListView.as_view(), name="receipts"),
    path(GRN, po_api.ReceiptDetailView.as_view(), name="receipt"),
    path(f"{GRN}/reverse", po_api.ReceiptReverseView.as_view(), name="receipt-reverse"),
    path(f"{ORG}reports/commitments", po_api.CommitmentReportView.as_view(), name="commitments"),
    path(f"{ORG}bills", api.BillListView.as_view(), name="bills"),
    path(f"{ORG}bills/overview", api.BillOverviewView.as_view(), name="bills-overview"),
    path(f"{ORG}bills/check-number", api.BillNumberCheckView.as_view(), name="bill-check-number"),
    path(f"{ORG}bills/duplicates", api.BillDuplicatesView.as_view(), name="bill-duplicates"),
    path(f"{ORG}bills/from-po", api.BillFromOrderView.as_view(), name="bill-from-po"),
    path(BILL, api.BillDetailView.as_view(), name="bill"),
    path(f"{BILL}/preview", api.BillPreviewView.as_view(), name="bill-preview"),
    path(f"{BILL}/submit", api.BillSubmitView.as_view(), name="bill-submit"),
    path(f"{BILL}/approve", api.BillApproveView.as_view(), name="bill-approve"),
    path(f"{BILL}/reject", api.BillRejectView.as_view(), name="bill-reject"),
    path(f"{BILL}/void", api.BillVoidView.as_view(), name="bill-void"),
    path(f"{BILL}/release-holdback", api.BillReleaseHoldbackView.as_view(), name="bill-release"),
    path(
        f"{ORG}recurring-bills",
        recurring_api.RecurringBillListView.as_view(),
        name="recurring-bills",
    ),
    path(
        f"{ORG}recurring-bills/schedule",
        recurring_api.RecurringBillScheduleView.as_view(),
        name="recurring-bills-schedule",
    ),
    path(RECURRING, recurring_api.RecurringBillDetailView.as_view(), name="recurring-bill"),
    path(
        f"{RECURRING}/pause",
        recurring_api.RecurringBillPauseView.as_view(),
        name="recurring-bill-pause",
    ),
    path(
        f"{RECURRING}/resume",
        recurring_api.RecurringBillResumeView.as_view(),
        name="recurring-bill-resume",
    ),
    path(
        f"{RECURRING}/preview",
        recurring_api.RecurringBillPreviewView.as_view(),
        name="recurring-bill-preview",
    ),
    path(
        f"{RECURRING}/history",
        recurring_api.RecurringBillHistoryView.as_view(),
        name="recurring-bill-history",
    ),
    path(
        f"{ORG}supplier-credits",
        supplier_credits_api.SupplierCreditListView.as_view(),
        name="supplier-credits",
    ),
    path(CREDIT, supplier_credits_api.SupplierCreditDetailView.as_view(), name="supplier-credit"),
    path(
        f"{CREDIT}/preview",
        supplier_credits_api.SupplierCreditPreviewView.as_view(),
        name="supplier-credit-preview",
    ),
    path(
        f"{CREDIT}/approve",
        supplier_credits_api.SupplierCreditApproveView.as_view(),
        name="supplier-credit-approve",
    ),
    path(
        f"{CREDIT}/bills",
        supplier_credits_api.SupplierCreditBillsView.as_view(),
        name="supplier-credit-bills",
    ),
    path(
        f"{CREDIT}/apply",
        supplier_credits_api.SupplierCreditApplyView.as_view(),
        name="supplier-credit-apply",
    ),
    path(
        f"{CREDIT}/refund",
        supplier_credits_api.SupplierCreditRefundView.as_view(),
        name="supplier-credit-refund",
    ),
    # Batch payments and cheques (E-06-T11).
    path(BATCHES, P.PaymentBatchListView.as_view(), name="payment-batches"),
    path(
        f"{BATCHES}/candidates",
        P.PaymentBatchCandidatesView.as_view(),
        name="payment-batch-candidates",
    ),
    path(BATCH, P.PaymentBatchDetailView.as_view(), name="payment-batch"),
    path(f"{BATCH}/generate", P.PaymentBatchGenerateView.as_view(), name="payment-batch-generate"),
    path(f"{BATCH}/file", P.PaymentBatchFileView.as_view(), name="payment-batch-file"),
    path(f"{BATCH}/mark-sent", P.PaymentBatchMarkSentView.as_view(), name="payment-batch-sent"),
    path(f"{BATCH}/confirm", P.PaymentBatchConfirmView.as_view(), name="payment-batch-confirm"),
    path(
        f"{BATCH}/issue-cheques",
        P.PaymentBatchIssueChequesView.as_view(),
        name="payment-batch-issue-cheques",
    ),
    path(f"{BATCH}/post", P.PaymentBatchPostView.as_view(), name="payment-batch-post"),
    path(f"{BATCH}/cancel", P.PaymentBatchCancelView.as_view(), name="payment-batch-cancel"),
    path(CHEQUES, P.ChequeListView.as_view(), name="cheques"),
    path(f"{CHEQUES}/print", P.ChequePrintView.as_view(), name="cheques-print"),
    path(f"{CHEQUES}/mark-cleared", P.ChequeMarkClearedView.as_view(), name="cheques-cleared"),
    path(f"{CHEQUES}/positive-pay", P.PositivePayView.as_view(), name="cheques-positive-pay"),
    path(CHEQUE, P.ChequeDetailView.as_view(), name="cheque"),
    path(f"{CHEQUE}/pdf", P.ChequePdfView.as_view(), name="cheque-pdf"),
    path(f"{CHEQUE}/void", P.ChequeVoidView.as_view(), name="cheque-void"),
    path(f"{CHEQUE}/reprint", P.ChequeReprintView.as_view(), name="cheque-reprint"),
    path(f"{CHEQUE}/stale", P.ChequeStaleView.as_view(), name="cheque-stale"),
    path(f"{ORG}eft-settings/<uuid:public_id>", P.EftSettingsView.as_view(), name="eft-settings"),
    path(
        f"{ORG}suppliers/<uuid:public_id>/bank-details",
        P.SupplierBankDetailsView.as_view(),
        name="supplier-bank-details",
    ),
    path(CLAIMS, expense_api.ExpenseClaimListView.as_view(), name="expense-claims"),
    path(
        f"{CLAIMS}/categories",
        expense_api.ExpenseCategoriesView.as_view(),
        name="expense-categories",
    ),
    path(
        f"{CLAIMS}/mileage-rate", expense_api.MileageRateView.as_view(), name="expense-mileage-rate"
    ),
    path(f"{CLAIMS}/receipts", expense_api.ReceiptUploadView.as_view(), name="expense-receipts"),
    path(
        f"{CLAIMS}/receipts/<uuid:public_id>/finalize",
        expense_api.ReceiptFinalizeView.as_view(),
        name="expense-receipt-finalize",
    ),
    path(CLAIM, expense_api.ExpenseClaimDetailView.as_view(), name="expense-claim"),
    path(f"{CLAIM}/submit", expense_api.ExpenseClaimSubmitView.as_view(), name="expense-submit"),
    path(f"{CLAIM}/approve", expense_api.ExpenseClaimApproveView.as_view(), name="expense-approve"),
    path(f"{CLAIM}/reject", expense_api.ExpenseClaimRejectView.as_view(), name="expense-reject"),
]
