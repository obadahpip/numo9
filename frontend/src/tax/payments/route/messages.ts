import { defineMessages } from "@/i18n";

/** Settings ▸ Tax payment route (P-06-T15). */
export const rm = defineMessages({
  title: {
    id: "tax.paymentRoute.title",
    defaultMessage: "Tax payment route",
    description: "Heading of Settings ▸ Tax payment route",
  },
  intro: {
    id: "tax.paymentRoute.intro",
    defaultMessage:
      "Choose how Numo9 sends your GST/HST, QST, payroll and corporate tax payments. You can always pay on the CRA or Revenu Québec site and record the payment here.",
    description: "Text under the heading",
  },
  routeLabel: {
    id: "tax.paymentRoute.routeLabel",
    defaultMessage: "How tax payments are sent",
    description: "Accessible name of the route radio cards",
  },
  providerHelp: {
    id: "tax.paymentRoute.providerHelp",
    defaultMessage:
      "A payment provider sends the money to the CRA or Revenu Québec and confirms it. Numo9 records the confirmation number.",
    description: "Description of the provider radio card",
  },
  bankFileHelp: {
    id: "tax.paymentRoute.bankFileHelp",
    defaultMessage:
      "Numo9 prepares a bill-payment file; you upload it to your online banking, then confirm here once the bank has processed it.",
    description: "Description of the bank-file radio card",
  },
  assistedHelp: {
    id: "tax.paymentRoute.assistedHelp",
    defaultMessage:
      "Numo9 fills in the details and opens CRA My Payment or Revenu Québec; you pay there and record the payment here.",
    description: "Description of the assisted-only radio card",
  },
  providerLabel: {
    id: "tax.paymentRoute.providerLabel",
    defaultMessage: "Payment provider",
    description: "Label of the provider select",
  },
  providerPlaceholder: {
    id: "tax.paymentRoute.providerPlaceholder",
    defaultMessage: "Choose a provider",
    description: "Placeholder of the provider select",
  },
  sandbox: {
    id: "tax.paymentRoute.sandbox",
    defaultMessage: "{label} (sandbox — no money moves)",
    description: "A sandbox provider in the select",
  },
  formatLabel: {
    id: "tax.paymentRoute.formatLabel",
    defaultMessage: "File format",
    description: "Label of the bank file format select",
  },
  originatorLabel: {
    id: "tax.paymentRoute.originatorLabel",
    defaultMessage: "EFT service the file is sent under",
    description: "Label of the EFT originator select (CPA 005 files)",
  },
  originatorPlaceholder: {
    id: "tax.paymentRoute.originatorPlaceholder",
    defaultMessage: "Choose an EFT service",
    description: "Placeholder of the EFT originator select",
  },
  accountLabel: {
    id: "tax.paymentRoute.accountLabel",
    defaultMessage: "Default bank account",
    description: "Label of the default source bank account select",
  },
  accountHelp: {
    id: "tax.paymentRoute.accountHelp",
    defaultMessage: "Payments leave from this account unless you choose another one when you pay.",
    description: "Help under the default bank account select",
  },
  accountNone: {
    id: "tax.paymentRoute.accountNone",
    defaultMessage: "No default — choose when paying",
    description: "Option: no default bank account",
  },
  assistedAlways: {
    id: "tax.paymentRoute.assistedAlways",
    defaultMessage:
      "Paying on the CRA or Revenu Québec site and recording it here stays available with every route.",
    description: "Note that the assisted route is always available",
  },
  save: { id: "tax.paymentRoute.save", defaultMessage: "Save route", description: "Button" },
  saved: {
    id: "tax.paymentRoute.saved",
    defaultMessage: "Tax payment route saved.",
    description: "Status after saving",
  },
  saveFailed: {
    id: "tax.paymentRoute.saveFailed",
    defaultMessage: "The route wasn't saved. Try again.",
    description: "Error when saving fails without a field message",
  },
  test: {
    id: "tax.paymentRoute.test",
    defaultMessage: "Test connection",
    description: "Button: check the provider's health",
  },
  testing: {
    id: "tax.paymentRoute.testing",
    defaultMessage: "Testing the connection…",
    description: "Live status while the test runs",
  },
  testOk: {
    id: "tax.paymentRoute.testOk",
    defaultMessage: "Connected. {message}",
    description: "Result of a successful connection test",
  },
  testOkLatency: {
    id: "tax.paymentRoute.testOkLatency",
    defaultMessage: "Connected in {ms} ms. {message}",
    description: "Result of a successful connection test with the time it took",
  },
  testNotConfigured: {
    id: "tax.paymentRoute.testNotConfigured",
    defaultMessage: "Not set up yet. {message}",
    description: "Result of a connection test when the provider isn't configured",
  },
  testFailed: {
    id: "tax.paymentRoute.testFailed",
    defaultMessage:
      "The provider isn't responding. Nothing was charged. {message} You can still pay on the CRA or Revenu Québec site and record it here.",
    description: "Result of a failed connection test",
  },
  readOnly: {
    id: "tax.paymentRoute.readOnly",
    defaultMessage: "Only people who manage tax payments can change the route.",
    description: "Shown to people without tax.payment_route.manage",
  },
  loadFailed: {
    id: "tax.paymentRoute.loadFailed",
    defaultMessage: "The tax payment route couldn't be loaded.",
    description: "Error state title",
  },
  retry: { id: "tax.paymentRoute.retry", defaultMessage: "Try again", description: "Button" },
});
