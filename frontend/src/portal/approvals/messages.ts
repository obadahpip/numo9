import { defineMessages } from "@/i18n";

/** The client portal's approvals inbox (O-05-T11). */
export const pv = defineMessages({
  title: {
    id: "portalApprovals.title",
    defaultMessage: "To approve",
    description: "Heading of the approvals inbox",
  },
  intro: {
    id: "portalApprovals.intro",
    defaultMessage:
      "Approve or send back what your team or your accountant prepared. Your approval limits apply.",
    description: "Under the heading",
  },
  empty: {
    id: "portalApprovals.empty",
    defaultMessage: "Nothing waits for your approval",
    description: "Empty state",
  },
  emptyBody: {
    id: "portalApprovals.emptyBody",
    defaultMessage: "You're all caught up.",
    description: "Empty state body",
  },
  kindBill: {
    id: "portalApprovals.kindBill",
    defaultMessage: "Bill",
    description: "Kind chip",
  },
  kindPurchaseOrder: {
    id: "portalApprovals.kindPurchaseOrder",
    defaultMessage: "Purchase order",
    description: "Kind chip",
  },
  kindExpenseClaim: {
    id: "portalApprovals.kindExpenseClaim",
    defaultMessage: "Expense claim",
    description: "Kind chip",
  },
  kindPayRun: {
    id: "portalApprovals.kindPayRun",
    defaultMessage: "Pay run",
    description: "Kind chip",
  },
  kindInvoice: {
    id: "portalApprovals.kindInvoice",
    defaultMessage: "Invoice",
    description: "Kind chip",
  },
  kindTaxPayment: {
    id: "portalApprovals.kindTaxPayment",
    defaultMessage: "Tax payment",
    description: "Kind chip",
  },
  kindEngagement: {
    id: "portalApprovals.kindEngagement",
    defaultMessage: "Engagement",
    description: "Kind chip",
  },
  kindOther: {
    id: "portalApprovals.kindOther",
    defaultMessage: "To approve",
    description: "Kind chip of another document kind",
  },
  approve: {
    id: "portalApprovals.approve",
    defaultMessage: "Approve",
    description: "Approve button",
  },
  reject: {
    id: "portalApprovals.reject",
    defaultMessage: "Send back",
    description: "Reject button: send back / cancel / decline with a reason",
  },
  sign: {
    id: "portalApprovals.sign",
    defaultMessage: "Sign the letter",
    description: "Engagement: approving is signing",
  },
  openApp: {
    id: "portalApprovals.openApp",
    defaultMessage: "Open in the app",
    description: "Kinds decided in the full app",
  },
  reason: {
    id: "portalApprovals.reason",
    defaultMessage: "Why are you sending it back?",
    description: "Reason field label",
  },
  confirmReject: {
    id: "portalApprovals.confirmReject",
    defaultMessage: "Send back with this reason",
    description: "Confirm the rejection",
  },
  cancel: {
    id: "portalApprovals.cancel",
    defaultMessage: "Cancel",
    description: "Cancel the rejection",
  },
  approved: {
    id: "portalApprovals.approved",
    defaultMessage: "Approved.",
    description: "Status after approving",
  },
  rejected: {
    id: "portalApprovals.rejected",
    defaultMessage: "Sent back.",
    description: "Status after rejecting",
  },
  failed: {
    id: "portalApprovals.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic failure",
  },
  blockedSelf: {
    id: "portalApprovals.blockedSelf",
    defaultMessage: "You created or submitted this: someone else approves it.",
    description: "Why the person can't approve: segregation of duties",
  },
  blockedLimit: {
    id: "portalApprovals.blockedLimit",
    defaultMessage: "Above your approval limit of {limit}.",
    description: "Why the person can't approve: limit",
  },
  blockedNoLimit: {
    id: "portalApprovals.blockedNoLimit",
    defaultMessage: "You have no approval limit for this kind of document.",
    description: "Why the person can't approve: no limit",
  },
  blockedOwner: {
    id: "portalApprovals.blockedOwner",
    defaultMessage: "Only an owner signs engagement letters.",
    description: "Why the person can't approve an engagement",
  },
  blockedOther: {
    id: "portalApprovals.blockedOther",
    defaultMessage: "View only.",
    description: "Why the person can't approve: other",
  },
  meta: {
    id: "portalApprovals.meta",
    defaultMessage: "{amount} · {date}",
    description: "Amount and date of an item",
  },
  loadFailed: {
    id: "portalApprovals.loadFailed",
    defaultMessage: "Your approvals couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "portalApprovals.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "portalApprovals.loading",
    defaultMessage: "Loading…",
    description: "Loading status",
  },
});
