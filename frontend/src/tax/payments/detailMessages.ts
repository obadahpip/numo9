import { defineMessages } from "@/i18n";

/** Payment detail (G-09-T31, wireframe G-09.3). */
export const dm = defineMessages({
  back: {
    id: "tax.payments.detail.back",
    defaultMessage: "Tax payments",
    description: "Back link to the list",
  },
  loading: {
    id: "tax.payments.detail.loading",
    defaultMessage: "Loading the payment…",
    description: "Live status",
  },
  loadFailed: {
    id: "tax.payments.detail.loadFailed",
    defaultMessage: "This payment couldn't be loaded.",
    description: "Error state",
  },
  retryLoad: {
    id: "tax.payments.detail.retryLoad",
    defaultMessage: "Try again",
    description: "Reload button",
  },
  title: {
    id: "tax.payments.detail.title",
    defaultMessage: "{amount} — {label}",
    description: "Heading: amount and obligation",
  },
  confirmation: {
    id: "tax.payments.detail.confirmation",
    defaultMessage: "Confirmation number",
    description: "Fact label",
  },
  paymentDate: {
    id: "tax.payments.detail.paymentDate",
    defaultMessage: "Payment date",
    description: "Fact label",
  },
  paidFrom: {
    id: "tax.payments.detail.paidFrom",
    defaultMessage: "Paid from",
    description: "Fact label",
  },
  route: { id: "tax.payments.detail.route", defaultMessage: "Route", description: "Fact label" },
  programAccount: {
    id: "tax.payments.detail.programAccount",
    defaultMessage: "Program account",
    description: "Fact label",
  },
  providerRef: {
    id: "tax.payments.detail.providerRef",
    defaultMessage: "Provider reference",
    description: "Fact label",
  },
  attempt: {
    id: "tax.payments.detail.attempt",
    defaultMessage: "Attempt",
    description: "Fact label",
  },
  journal: {
    id: "tax.payments.detail.journal",
    defaultMessage: "Journal {number}",
    description: "Link to the posted journal",
  },
  receipt: {
    id: "tax.payments.detail.receipt",
    defaultMessage: "Download receipt (PDF)",
    description: "Receipt button",
  },
  receiptPending: {
    id: "tax.payments.detail.receiptPending",
    defaultMessage: "The receipt is being prepared and will be in Documents shortly.",
    description: "Confirmed payment without its receipt yet",
  },
  postingError: {
    id: "tax.payments.detail.postingError",
    defaultMessage: "Not posted yet: {reason}",
    description: "Posting problem",
  },
  failure: {
    id: "tax.payments.detail.failure",
    defaultMessage: "Why it failed: {reason}",
    description: "Failure reason",
  },
  nextStep: {
    id: "tax.payments.detail.nextStep",
    defaultMessage:
      "The tax is still owing. Try again, or pay on the agency's site and record it in Tax payments.",
    description: "Suggestion after a failure",
  },
  nextStepLink: {
    id: "tax.payments.detail.nextStepLink",
    defaultMessage: "Open the agency's payment site",
    description: "Deep link after a failure",
  },
  timeline: {
    id: "tax.payments.detail.timeline",
    defaultMessage: "Status history",
    description: "Timeline heading",
  },
  eventCreated: {
    id: "tax.payments.detail.eventCreated",
    defaultMessage: "{to}",
    description: "First event: the status it started in",
  },
  eventMoved: {
    id: "tax.payments.detail.eventMoved",
    defaultMessage: "{from} → {to}",
    description: "Event: a status change",
  },
  eventBy: {
    id: "tax.payments.detail.eventBy",
    defaultMessage: "{when} · {who}",
    description: "Event: when and by whom (or what)",
  },
  eventRef: {
    id: "tax.payments.detail.eventRef",
    defaultMessage: "Reference {ref}",
    description: "Event detail: provider reference",
  },
  eventConfirmation: {
    id: "tax.payments.detail.eventConfirmation",
    defaultMessage: "Confirmation {number}",
    description: "Event detail",
  },
  actions: {
    id: "tax.payments.detail.actions",
    defaultMessage: "Actions",
    description: "Actions heading",
  },
  approve: {
    id: "tax.payments.detail.approve",
    defaultMessage: "Approve and send",
    description: "Approve button",
  },
  cancel: {
    id: "tax.payments.detail.cancel",
    defaultMessage: "Cancel payment",
    description: "Cancel button",
  },
  cancelReason: {
    id: "tax.payments.detail.cancelReason",
    defaultMessage: "Reason (optional)",
    description: "Cancel reason field",
  },
  cancelConfirm: {
    id: "tax.payments.detail.cancelConfirm",
    defaultMessage: "Cancel this payment",
    description: "Confirm cancel button",
  },
  keep: {
    id: "tax.payments.detail.keep",
    defaultMessage: "Keep it",
    description: "Dismiss the cancel dialog",
  },
  cancelHelp: {
    id: "tax.payments.detail.cancelHelp",
    defaultMessage: "Nothing has been posted, so nothing is reversed. The tax stays owing.",
    description: "Text of the cancel dialog",
  },
  retry: {
    id: "tax.payments.detail.retry",
    defaultMessage: "Try again",
    description: "Retry a failed payment",
  },
  send: {
    id: "tax.payments.detail.send",
    defaultMessage: "Send again",
    description: "Resend an initiated payment",
  },
  bankFile: {
    id: "tax.payments.detail.bankFile",
    defaultMessage: "Download bill-payment file",
    description: "Bank file link",
  },
  bankReference: {
    id: "tax.payments.detail.bankReference",
    defaultMessage: "Bank's reference",
    description: "Field label",
  },
  confirmBank: {
    id: "tax.payments.detail.confirmBank",
    defaultMessage: "Confirm the bank processed it",
    description: "Button",
  },
  done: {
    id: "tax.payments.detail.done",
    defaultMessage: "Payment {status}.",
    description: "Live status after an action",
  },
});
