import { defineMessages } from "@/i18n";

/** Batch payments (E-06-T12…T14): the batch builder, a batch and the cheque register. */
export const pbm = defineMessages({
  listTitle: {
    id: "purchases.payments.listTitle",
    defaultMessage: "Batch payments",
    description: "Heading of the payment batches list",
  },
  add: {
    id: "purchases.payments.add",
    defaultMessage: "New batch",
    description: "Link to the batch builder",
  },
  registerLink: {
    id: "purchases.payments.registerLink",
    defaultMessage: "Cheque register",
    description: "Link from the batches list to the cheque register",
  },
  emptyTitle: {
    id: "purchases.payments.emptyTitle",
    defaultMessage: "No payment batches yet",
    description: "Empty batches list",
  },
  emptyBody: {
    id: "purchases.payments.emptyBody",
    defaultMessage: "Pay many bills at once by EFT file or by printed cheques.",
    description: "Empty batches list",
  },
  listFailed: {
    id: "purchases.payments.listFailed",
    defaultMessage: "The payment batches couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "purchases.payments.retry", defaultMessage: "Try again", description: "Button" },
  failed: {
    id: "purchases.payments.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic refusal when the server gave no reason",
  },
  busy: { id: "purchases.payments.busy", defaultMessage: "Working…", description: "Busy label" },
  method: {
    id: "purchases.payments.method",
    defaultMessage: "{method, select, eft {EFT file} cheque {Cheques} other {Bank payment}}",
    description: "Payment method of a batch",
  },
  methodLabel: {
    id: "purchases.payments.methodLabel",
    defaultMessage: "Pay by",
    description: "Field: payment method",
  },
  status: {
    id: "purchases.payments.status",
    defaultMessage:
      "{status, select, draft {Draft} generated {File ready} sent {Sent to the bank} confirmed {Confirmed} other {Cancelled}}",
    description: "Batch status badge",
  },
  paymentDate: {
    id: "purchases.payments.paymentDate",
    defaultMessage: "Payment date",
    description: "Field",
  },
  bankAccount: {
    id: "purchases.payments.bankAccount",
    defaultMessage: "Pay from",
    description: "Field: the bank account the bills are paid from",
  },
  reference: {
    id: "purchases.payments.reference",
    defaultMessage: "Reference",
    description: "Field",
  },
  total: { id: "purchases.payments.total", defaultMessage: "Total", description: "Column" },
  statusColumn: {
    id: "purchases.payments.statusColumn",
    defaultMessage: "Status",
    description: "Column",
  },
  builderTitle: {
    id: "purchases.payments.builderTitle",
    defaultMessage: "New payment batch",
    description: "Heading of the batch builder",
  },
  filters: {
    id: "purchases.payments.filters",
    defaultMessage: "Filters",
    description: "Name of the filter chips group",
  },
  chip: {
    id: "purchases.payments.chip",
    defaultMessage:
      "{chip, select, due7 {Due ≤ 7 days} overdue {Overdue} other {Discount ends soon}}",
    description: "Filter chip of the batch builder",
  },
  search: {
    id: "purchases.payments.search",
    defaultMessage: "Search supplier or bill",
    description: "Search box of the batch builder",
  },
  selectAll: {
    id: "purchases.payments.selectAll",
    defaultMessage: "Select all shown",
    description: "Checkbox that selects every bill the filters show",
  },
  selectBill: {
    id: "purchases.payments.selectBill",
    defaultMessage: "Pay {bill}",
    description: "Row checkbox (the bill number)",
  },
  bill: { id: "purchases.payments.bill", defaultMessage: "Bill", description: "Column" },
  supplier: {
    id: "purchases.payments.supplier",
    defaultMessage: "Supplier",
    description: "Column",
  },
  dueDate: { id: "purchases.payments.dueDate", defaultMessage: "Due", description: "Column" },
  amountDue: {
    id: "purchases.payments.amountDue",
    defaultMessage: "Owed",
    description: "Column: what the bill owes",
  },
  payAmount: {
    id: "purchases.payments.payAmount",
    defaultMessage: "Pay",
    description: "Column: the amount to pay",
  },
  payAmountFor: {
    id: "purchases.payments.payAmountFor",
    defaultMessage: "Amount to pay on {bill}",
    description: "Accessible name of a row's amount field",
  },
  discountBadge: {
    id: "purchases.payments.discountBadge",
    defaultMessage: "Save {amount}",
    description: "Badge: the early-payment discount open on the bill",
  },
  excluded: {
    id: "purchases.payments.excluded",
    defaultMessage: "Not by EFT: {reason}",
    description: "Why a bill can't be chosen for an EFT batch",
  },
  noBills: {
    id: "purchases.payments.noBills",
    defaultMessage: "No bills awaiting payment match these filters.",
    description: "Empty state of the builder's bill list",
  },
  overBill: {
    id: "purchases.payments.overBill",
    defaultMessage: "More than {bill} owes.",
    description: "Row error",
  },
  notPositive: {
    id: "purchases.payments.notPositive",
    defaultMessage: "Pay more than 0.00.",
    description: "Row error",
  },
  totalsBar: {
    id: "purchases.payments.totalsBar",
    defaultMessage: "Batch totals",
    description: "Name of the totals bar",
  },
  totalsCount: {
    id: "purchases.payments.totalsCount",
    defaultMessage:
      "{count, plural, one {# bill} other {# bills}} · {suppliers, plural, one {# supplier} other {# suppliers}}",
    description: "Totals bar: bills and suppliers chosen",
  },
  totalsPaid: {
    id: "purchases.payments.totalsPaid",
    defaultMessage: "To pay {amount}",
    description: "Totals bar: cash paid",
  },
  totalsDiscount: {
    id: "purchases.payments.totalsDiscount",
    defaultMessage: "Discounts {amount}",
    description: "Totals bar: early-payment discounts taken",
  },
  createBatch: {
    id: "purchases.payments.createBatch",
    defaultMessage: "Create batch",
    description: "Button of the builder",
  },
  chooseBills: {
    id: "purchases.payments.chooseBills",
    defaultMessage: "Choose at least one bill to pay.",
    description: "Builder error",
  },
  noBankAccounts: {
    id: "purchases.payments.noBankAccounts",
    defaultMessage: "Add a bank account to pay bills from.",
    description: "Builder: no bank account",
  },
  batchFailed: {
    id: "purchases.payments.batchFailed",
    defaultMessage: "This payment batch couldn't be loaded.",
    description: "Error state of a batch",
  },
  batchTitle: {
    id: "purchases.payments.batchTitle",
    defaultMessage:
      "{method, select, eft {EFT batch} cheque {Cheque batch} other {Bank payment batch}} of {date}",
    description: "Heading of a payment batch (method and payment date)",
  },
  totalsDiscountLabel: {
    id: "purchases.payments.totalsDiscountLabel",
    defaultMessage: "Early-payment discounts",
    description: "Batch summary",
  },
  fileTitle: {
    id: "purchases.payments.fileTitle",
    defaultMessage: "EFT file (CPA 005)",
    description: "Heading of the batch's EFT file panel",
  },
  fileNumber: {
    id: "purchases.payments.fileNumber",
    defaultMessage: "File creation number {number}",
    description: "EFT file panel",
  },
  checksum: {
    id: "purchases.payments.checksum",
    defaultMessage: "SHA-256 checksum: {sha256}",
    description: "EFT file panel: the file's checksum, to compare with the bank's upload page",
  },
  download: {
    id: "purchases.payments.download",
    defaultMessage: "Download {name}",
    description: "Link that downloads the EFT file",
  },
  uploadHint: {
    id: "purchases.payments.uploadHint",
    defaultMessage: "Upload the file in your bank's business banking, then mark the batch as sent.",
    description: "EFT file panel",
  },
  step: {
    id: "purchases.payments.step",
    defaultMessage:
      "{step, select, generate {Generate EFT file} markSent {Mark as sent} confirm {Confirm with the bank} issueCheques {Issue cheques} other {Post payments}}",
    description: "Button: the batch's next step",
  },
  done: {
    id: "purchases.payments.done",
    defaultMessage:
      "{step, select, generate {EFT file ready.} markSent {Marked as sent.} confirm {Confirmed.} issueCheques {Cheques issued.} cancel {Batch cancelled.} other {Payments posted.}}",
    description: "Notice after a batch step",
  },
  printCheques: {
    id: "purchases.payments.printCheques",
    defaultMessage: "Preview and print cheques",
    description: "Link from a cheque batch to its cheques in the register",
  },
  cancelBatch: {
    id: "purchases.payments.cancelBatch",
    defaultMessage: "Cancel batch",
    description: "Button",
  },
  cancelTitle: {
    id: "purchases.payments.cancelTitle",
    defaultMessage: "Cancel this batch?",
    description: "Dialog title",
  },
  cancelBody: {
    id: "purchases.payments.cancelBody",
    defaultMessage:
      "Its payments are voided — posted ones are reversed and the bills owe again — and its cheques are voided.",
    description: "Dialog body",
  },
  close: { id: "purchases.payments.close", defaultMessage: "Close", description: "Button" },
  reason: {
    id: "purchases.payments.reason",
    defaultMessage: "Reason (required)",
    description: "Field of the cancel and void dialogs",
  },
  paymentsCaption: {
    id: "purchases.payments.paymentsCaption",
    defaultMessage: "{count, plural, one {# payment} other {# payments}}",
    description: "Caption of the batch's payments table",
  },
  paymentStatus: {
    id: "purchases.payments.paymentStatus",
    defaultMessage: "Status",
    description: "Column: payment status",
  },
  paymentState: {
    id: "purchases.payments.paymentState",
    defaultMessage: "{status, select, pending {Not posted} posted {Posted} other {Void}}",
    description: "Status of one bill payment",
  },
  discountColumn: {
    id: "purchases.payments.discountColumn",
    defaultMessage: "Discount",
    description: "Column: early-payment discount taken",
  },
  chequeNumber: {
    id: "purchases.payments.chequeNumber",
    defaultMessage: "Cheque {number}",
    description: "The cheque that pays a bill",
  },
  registerTitle: {
    id: "purchases.payments.registerTitle",
    defaultMessage: "Cheque register",
    description: "Heading of the cheque register",
  },
  registerFailed: {
    id: "purchases.payments.registerFailed",
    defaultMessage: "The cheque register couldn't be loaded.",
    description: "Error state",
  },
  noCheques: {
    id: "purchases.payments.noCheques",
    defaultMessage: "No cheques here.",
    description: "Empty register",
  },
  statusFilter: {
    id: "purchases.payments.statusFilter",
    defaultMessage: "Cheque status",
    description: "Name of the register's status chips",
  },
  allCheques: {
    id: "purchases.payments.allCheques",
    defaultMessage: "All",
    description: "Status chip: every cheque",
  },
  chequeStatus: {
    id: "purchases.payments.chequeStatus",
    defaultMessage:
      "{status, select, issued {Issued} printed {Printed} cleared {Cleared} stale {Stale-dated} other {Void}}",
    description: "Cheque status chip",
  },
  statusChip: {
    id: "purchases.payments.statusChip",
    defaultMessage:
      "{status, select, issued {Issued} printed {Printed} cleared {Cleared} stale {Stale-dated} other {Void}} ({count})",
    description: "Register status chip with its count",
  },
  select: { id: "purchases.payments.select", defaultMessage: "Select", description: "Column" },
  selectCheque: {
    id: "purchases.payments.selectCheque",
    defaultMessage: "Select cheque {number}",
    description: "Row checkbox",
  },
  chequeColumn: {
    id: "purchases.payments.chequeColumn",
    defaultMessage: "Cheque",
    description: "Column: cheque number",
  },
  dateColumn: {
    id: "purchases.payments.dateColumn",
    defaultMessage: "Date",
    description: "Column",
  },
  payee: { id: "purchases.payments.payee", defaultMessage: "Payee", description: "Column" },
  amount: { id: "purchases.payments.amount", defaultMessage: "Amount", description: "Column" },
  actions: { id: "purchases.payments.actions", defaultMessage: "Actions", description: "Column" },
  preview: {
    id: "purchases.payments.preview",
    defaultMessage: "Preview",
    description: "Button: the cheque's print preview",
  },
  previewTitle: {
    id: "purchases.payments.previewTitle",
    defaultMessage: "Cheque {number}",
    description: "Title of the print preview",
  },
  previewBody: {
    id: "purchases.payments.previewBody",
    defaultMessage:
      "Letter, cheque on top with two vouchers, at 100 %. Print at actual size on cheque stock.",
    description: "Print preview hint",
  },
  previewFailed: {
    id: "purchases.payments.previewFailed",
    defaultMessage:
      "The cheque can't be shown: check that the bank account's transit, institution and cheque account numbers are entered.",
    description: "Print preview error (the MICR numbers are missing)",
  },
  print: { id: "purchases.payments.print", defaultMessage: "Print", description: "Button" },
  printSelected: {
    id: "purchases.payments.printSelected",
    defaultMessage: "Print {count, plural, =0 {cheques} one {# cheque} other {# cheques}}",
    description: "Button: print the selected cheques",
  },
  printedDone: {
    id: "purchases.payments.printedDone",
    defaultMessage: "{count, plural, one {# cheque} other {# cheques}} sent to print.",
    description: "Notice",
  },
  markCleared: {
    id: "purchases.payments.markCleared",
    defaultMessage: "Mark {count, plural, =0 {cheques} one {# cheque} other {# cheques}} cleared",
    description: "Button: bulk mark cleared",
  },
  clearedDone: {
    id: "purchases.payments.clearedDone",
    defaultMessage: "{count, plural, one {# cheque} other {# cheques}} marked cleared.",
    description: "Notice",
  },
  reprint: {
    id: "purchases.payments.reprint",
    defaultMessage: "Reprint",
    description: "Button: reprint a misfed cheque under the next number",
  },
  reprinted: {
    id: "purchases.payments.reprinted",
    defaultMessage: "Cheque {old} is void; reprinted as {number}.",
    description: "Notice",
  },
  voidButton: {
    id: "purchases.payments.voidButton",
    defaultMessage: "Void",
    description: "Button",
  },
  voidTitle: {
    id: "purchases.payments.voidTitle",
    defaultMessage: "Void cheque {number}?",
    description: "Dialog title",
  },
  voidBody: {
    id: "purchases.payments.voidBody",
    defaultMessage:
      "The payments on this cheque are reversed and the bills owe again. This can't be undone.",
    description: "Dialog body",
  },
  voidConfirm: {
    id: "purchases.payments.voidConfirm",
    defaultMessage: "Void cheque {number}",
    description: "Dialog button",
  },
  reasonRequired: {
    id: "purchases.payments.reasonRequired",
    defaultMessage: "Say why the cheque is voided.",
    description: "Void dialog error",
  },
  voided: {
    id: "purchases.payments.voided",
    defaultMessage: "Cheque {number} is void.",
    description: "Notice",
  },
});
