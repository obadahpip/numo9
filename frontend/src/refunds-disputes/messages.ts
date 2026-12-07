import { defineMessages } from "@/i18n";

/** Refunds & disputes (P-05-T08; wireframes p05-630 … p05-632). */
export const m = defineMessages({
  title: {
    id: "refundsDisputes.title",
    defaultMessage: "Refunds & disputes",
    description: "Heading",
  },
  loading: { id: "refundsDisputes.loading", defaultMessage: "Loading…", description: "Loading" },
  loadError: {
    id: "refundsDisputes.loadError",
    defaultMessage: "This couldn't be loaded. Try again in a moment.",
    description: "Load failed",
  },
  needsResponseTitle: {
    id: "refundsDisputes.needsResponse.title",
    defaultMessage: "Disputes needing a response",
    description: "Heading of the urgent disputes",
  },
  disputeCard: {
    id: "refundsDisputes.disputeCard",
    defaultMessage: "Dispute · {customer} · {invoice} · {amount} · {reason}",
    description: "One dispute needing a response",
  },
  dueBy: {
    id: "refundsDisputes.dueBy",
    defaultMessage:
      "Needs response by {date} — {days, plural, =0 {today} one {# day left} other {# days left}}",
    description: "The countdown of a dispute",
  },
  respond: {
    id: "refundsDisputes.respond",
    defaultMessage: "Respond",
    description: "Opens the dispute",
  },
  disputes: { id: "refundsDisputes.disputes", defaultMessage: "Disputes", description: "Heading" },
  refunds: { id: "refundsDisputes.refunds", defaultMessage: "Refunds", description: "Heading" },
  noDisputes: {
    id: "refundsDisputes.noDisputes",
    defaultMessage: "No disputes.",
    description: "Empty",
  },
  noRefunds: {
    id: "refundsDisputes.noRefunds",
    defaultMessage: "No refunds yet.",
    description: "Empty",
  },
  colDate: { id: "refundsDisputes.col.date", defaultMessage: "Date", description: "Column" },
  colCustomer: {
    id: "refundsDisputes.col.customer",
    defaultMessage: "Customer",
    description: "Column",
  },
  colInvoice: {
    id: "refundsDisputes.col.invoice",
    defaultMessage: "Invoice",
    description: "Column",
  },
  colAmount: { id: "refundsDisputes.col.amount", defaultMessage: "Amount", description: "Column" },
  colStatus: { id: "refundsDisputes.col.status", defaultMessage: "Status", description: "Column" },
  colDue: {
    id: "refundsDisputes.col.due",
    defaultMessage: "Needs response by",
    description: "Column",
  },
  colPosted: { id: "refundsDisputes.col.posted", defaultMessage: "Posted", description: "Column" },
  colMadeIn: { id: "refundsDisputes.col.madeIn", defaultMessage: "Made in", description: "Column" },
  madeNumo9: {
    id: "refundsDisputes.made.numo9",
    defaultMessage: "Numo9",
    description: "Refund made in Numo9",
  },
  madeDashboard: {
    id: "refundsDisputes.made.dashboard",
    defaultMessage: "Stripe dashboard",
    description: "Refund made in the Stripe dashboard",
  },
  daysShort: {
    id: "refundsDisputes.daysShort",
    defaultMessage: "{date} · {days, plural, =0 {today} one {# day} other {# days}}",
    description: "Deadline cell: Dec 18 · 6 days",
  },
  none: { id: "refundsDisputes.none", defaultMessage: "—", description: "Empty cell" },
  // ---- refund dialog (p05-631) ----
  refund: {
    id: "refundsDisputes.refund",
    defaultMessage: "Refund",
    description: "Opens the refund dialog",
  },
  dialogTitle: {
    id: "refundsDisputes.dialog.title",
    defaultMessage: "Refund payment — {invoice}",
    description: "Refund dialog title",
  },
  dialogPaid: {
    id: "refundsDisputes.dialog.paid",
    defaultMessage: "{method} · paid {amount} · refunded so far {refunded}",
    description: "Under the refund dialog title",
  },
  amount: { id: "refundsDisputes.dialog.amount", defaultMessage: "Amount", description: "Field" },
  upTo: {
    id: "refundsDisputes.dialog.upTo",
    defaultMessage: "Up to {amount}",
    description: "Next to the amount",
  },
  reason: { id: "refundsDisputes.dialog.reason", defaultMessage: "Reason", description: "Field" },
  reasonRequested: {
    id: "refundsDisputes.reason.requested",
    defaultMessage: "Requested by the customer",
    description: "Refund reason",
  },
  reasonDuplicate: {
    id: "refundsDisputes.reason.duplicate",
    defaultMessage: "Duplicate payment",
    description: "Refund reason",
  },
  reasonFraudulent: {
    id: "refundsDisputes.reason.fraudulent",
    defaultMessage: "Fraudulent payment",
    description: "Refund reason",
  },
  reasonOther: {
    id: "refundsDisputes.reason.other",
    defaultMessage: "Other",
    description: "Refund reason",
  },
  note: {
    id: "refundsDisputes.dialog.note",
    defaultMessage: "Note (shown in the journal)",
    description: "Field",
  },
  previewTitle: {
    id: "refundsDisputes.dialog.preview",
    defaultMessage: "Posting preview — {date}",
    description: "Heading of the posting preview",
  },
  debit: { id: "refundsDisputes.dialog.debit", defaultMessage: "Debit", description: "Column" },
  lineWithContact: {
    id: "refundsDisputes.dialog.lineWithContact",
    defaultMessage: "{account} — {contact}",
    description: "A preview line naming the customer",
  },
  credit: { id: "refundsDisputes.dialog.credit", defaultMessage: "Credit", description: "Column" },
  account: {
    id: "refundsDisputes.dialog.account",
    defaultMessage: "Account",
    description: "Column",
  },
  balanceAfter: {
    id: "refundsDisputes.dialog.balanceAfter",
    defaultMessage: "The invoice owes {amount} after the refund, unless you issue a credit note.",
    description: "Under the posting preview",
  },
  cancel: { id: "refundsDisputes.dialog.cancel", defaultMessage: "Cancel", description: "Button" },
  close: {
    id: "refundsDisputes.dialog.close",
    defaultMessage: "Close",
    description: "Dialog close",
  },
  refundAmount: {
    id: "refundsDisputes.dialog.refundAmount",
    defaultMessage: "Refund {amount}",
    description: "Button refunding the amount",
  },
  refunding: {
    id: "refundsDisputes.dialog.refunding",
    defaultMessage: "Refunding…",
    description: "Busy",
  },
  refunded: {
    id: "refundsDisputes.dialog.done",
    defaultMessage: "Refunded {amount}. Journal {journal}.",
    description: "After the refund",
  },
  // ---- dispute detail (p05-632) ----
  disputeTitle: {
    id: "refundsDisputes.dispute.title",
    defaultMessage: "Dispute — {invoice} · {amount}",
    description: "Dispute detail heading",
  },
  disputeReason: {
    id: "refundsDisputes.dispute.reason",
    defaultMessage: "Reason: {reason} · status: {status}",
    description: "Under the heading",
  },
  checklist: {
    id: "refundsDisputes.dispute.checklist",
    defaultMessage: "Evidence checklist",
    description: "Heading",
  },
  available: {
    id: "refundsDisputes.dispute.available",
    defaultMessage: "Included",
    description: "Checklist item included",
  },
  missing: {
    id: "refundsDisputes.dispute.missing",
    defaultMessage: "Not available",
    description: "Checklist item missing",
  },
  addFile: {
    id: "refundsDisputes.dispute.addFile",
    defaultMessage: "Add a file (PDF, PNG, JPG ≤ 5 MB)",
    description: "File input label",
  },
  evidenceNote: {
    id: "refundsDisputes.dispute.note",
    defaultMessage: "Note for Stripe (what happened, from your side)",
    description: "Textarea label",
  },
  submit: {
    id: "refundsDisputes.dispute.submit",
    defaultMessage: "Submit evidence to Stripe",
    description: "Button",
  },
  submitted: {
    id: "refundsDisputes.dispute.submitted",
    defaultMessage: "Evidence submitted on {date}.",
    description: "After submission",
  },
  booksTitle: {
    id: "refundsDisputes.dispute.books",
    defaultMessage: "What happens in the books",
    description: "Heading",
  },
  booksOpen: {
    id: "refundsDisputes.dispute.booksOpen",
    defaultMessage: "While it's open nothing is posted: Stripe holds the money.",
    description: "Books explanation",
  },
  booksLost: {
    id: "refundsDisputes.dispute.booksLost",
    defaultMessage:
      "If it's lost: the payment is reversed (Dr Accounts receivable / Cr Stripe Clearing) and Stripe's dispute fee goes to processing fees.",
    description: "Books explanation",
  },
  booksWon: {
    id: "refundsDisputes.dispute.booksWon",
    defaultMessage: "If it's won: the payment stands (reinstated if a loss had been posted).",
    description: "Books explanation",
  },
  outcomeLost: {
    id: "refundsDisputes.dispute.outcomeLost",
    defaultMessage: "Lost — fee {fee}; posted in journal {journal}.",
    description: "Outcome",
  },
  outcomeWon: {
    id: "refundsDisputes.dispute.outcomeWon",
    defaultMessage: "Won — the payment stands.",
    description: "Outcome",
  },
  tileCount: {
    id: "refundsDisputes.tile.count",
    defaultMessage: "{count, plural, one {# dispute needs} other {# disputes need}} a response",
    description: "Dashboard tile headline",
  },
  tileNone: {
    id: "refundsDisputes.tile.none",
    defaultMessage: "No dispute needs a response.",
    description: "Dashboard tile 0 state",
  },
  tileItem: {
    id: "refundsDisputes.tile.item",
    defaultMessage: "{customer} — {amount}",
    description: "One dispute in the tile",
  },
  tileOpen: {
    id: "refundsDisputes.tile.open",
    defaultMessage: "Open refunds & disputes",
    description: "Tile link",
  },
  back: {
    id: "refundsDisputes.back",
    defaultMessage: "Refunds & disputes",
    description: "Back link",
  },
});
