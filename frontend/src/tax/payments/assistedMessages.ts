import { defineMessages } from "@/i18n";

/** Assisted route panel (G-09-T30, flow F2). */
export const am = defineMessages({
  title: {
    id: "tax.payments.assisted.title",
    defaultMessage: "Pay on the {agency} site and record it here",
    description: "Heading of the assisted route panel",
  },
  intro: {
    id: "tax.payments.assisted.intro",
    defaultMessage:
      "Copy these details into the {agency}'s online payment, pay there, then record the payment below. Numo9 posts it the same way as a payment sent from here.",
    description: "Text of the assisted route panel",
  },
  businessNumber: {
    id: "tax.payments.assisted.businessNumber",
    defaultMessage: "Business Number",
    description: "Copy row",
  },
  programAccount: {
    id: "tax.payments.assisted.programAccount",
    defaultMessage: "Program account",
    description: "Copy row",
  },
  periodEnd: {
    id: "tax.payments.assisted.periodEnd",
    defaultMessage: "Period end",
    description: "Copy row",
  },
  amount: { id: "tax.payments.assisted.amount", defaultMessage: "Amount", description: "Copy row" },
  reference: {
    id: "tax.payments.assisted.reference",
    defaultMessage: "Remittance reference",
    description: "Copy row",
  },
  copy: { id: "tax.payments.assisted.copy", defaultMessage: "Copy", description: "Copy button" },
  copyLabel: {
    id: "tax.payments.assisted.copyLabel",
    defaultMessage: "Copy {label}",
    description: "Accessible name of a copy button",
  },
  copied: {
    id: "tax.payments.assisted.copied",
    defaultMessage: "{label} copied.",
    description: "Live status after copying",
  },
  copyFailed: {
    id: "tax.payments.assisted.copyFailed",
    defaultMessage: "{label} couldn't be copied: select it and copy it yourself.",
    description: "Live status when the clipboard is unavailable",
  },
  openCra: {
    id: "tax.payments.assisted.openCra",
    defaultMessage: "Pay on CRA My Payment",
    description: "Deep link to the CRA",
  },
  openRq: {
    id: "tax.payments.assisted.openRq",
    defaultMessage: "Pay on Revenu Québec",
    description: "Deep link to Revenu Québec",
  },
  newTab: {
    id: "tax.payments.assisted.newTab",
    defaultMessage: "(opens in a new tab)",
    description: "Screen-reader note of the deep link",
  },
  recordTitle: {
    id: "tax.payments.assisted.recordTitle",
    defaultMessage: "I've paid — record it",
    description: "Heading of the record form",
  },
  paidOn: {
    id: "tax.payments.assisted.paidOn",
    defaultMessage: "Payment date",
    description: "Field label",
  },
  confirmationNo: {
    id: "tax.payments.assisted.confirmationNo",
    defaultMessage: "Confirmation number",
    description: "Field label",
  },
  paidFrom: {
    id: "tax.payments.assisted.paidFrom",
    defaultMessage: "Paid from",
    description: "Field label: bank account",
  },
  chooseAccount: {
    id: "tax.payments.assisted.chooseAccount",
    defaultMessage: "Choose a bank account",
    description: "Placeholder",
  },
  amountPaid: {
    id: "tax.payments.assisted.amountPaid",
    defaultMessage: "Amount paid",
    description: "Field label",
  },
  another: {
    id: "tax.payments.assisted.another",
    defaultMessage: "This is another payment — record it",
    description: "Checkbox confirming a payment that looks like a duplicate",
  },
  recordButton: {
    id: "tax.payments.assisted.recordButton",
    defaultMessage: "Record payment",
    description: "Submit button",
  },
  recorded: {
    id: "tax.payments.assisted.recorded",
    defaultMessage: "{amount} recorded, confirmation {number}. It's posted to your books.",
    description: "Success message after recording",
  },
  openPayment: {
    id: "tax.payments.assisted.openPayment",
    defaultMessage: "See the payment",
    description: "Link",
  },
  failed: {
    id: "tax.payments.assisted.failed",
    defaultMessage: "The payment couldn't be recorded. Try again.",
    description: "Generic error",
  },
});
