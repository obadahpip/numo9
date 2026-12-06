import { defineMessages } from "@/i18n";

/** Trial funnel copy (Q-01-T16, T17) — original wording, for client review. */
export const trialMessages = defineMessages({
  pageTitle: {
    id: "web.trial.pageTitle",
    defaultMessage: "Start your free trial",
    description: "Browser tab title of the trial funnel",
  },
  businessTitle: {
    id: "web.trial.businessTitle",
    defaultMessage: "About your business",
    description: "Trial funnel step 2 heading",
  },
  businessName: {
    id: "web.trial.businessName",
    defaultMessage: "Business name",
    description: "Field label",
  },
  businessHint: {
    id: "web.trial.businessHint",
    defaultMessage: "The name people know, e.g. 'Refined Interiors Inc.'.",
    description: "Hint under the business name",
  },
  bn: {
    id: "web.trial.bn",
    defaultMessage: "Business Number",
    description: "Field label (CRA nine-digit BN)",
  },
  bnHint: {
    id: "web.trial.bnHint",
    defaultMessage:
      "The 9 digits on your CRA letters. We use it so each business gets one free trial.",
    description: "Hint under the BN field",
  },
  businessRequired: {
    id: "web.trial.businessRequired",
    defaultMessage: "Enter your business name, e.g. 'Refined Interiors Inc.'.",
    description: "Validation",
  },
  bnInvalid: {
    id: "web.trial.bnInvalid",
    defaultMessage: "Enter the 9-digit Business Number, e.g. 123456782 — or leave it empty.",
    description: "Validation",
  },
  packageTitle: {
    id: "web.trial.packageTitle",
    defaultMessage: "Choose a package",
    description: "Trial funnel step 3 heading",
  },
  packageLegend: {
    id: "web.trial.packageLegend",
    defaultMessage: "Package after the trial",
    description: "Legend of the package choice",
  },
  packageNote: {
    id: "web.trial.packageNote",
    defaultMessage:
      "Your trial includes every product for 30 days. You pay for this package only when you subscribe.",
    description: "Under the package choice",
  },
  packageLater: {
    id: "web.trial.packageLater",
    defaultMessage: "Decide later",
    description: "Package choice: none yet",
  },
  packageLaterBody: {
    id: "web.trial.packageLaterBody",
    defaultMessage: "Try everything first and pick a package before the trial ends.",
    description: "Explains 'Decide later'",
  },
  perMonth: {
    id: "web.trial.perMonth",
    defaultMessage: "{price} per month, before GST/HST",
    description: "Monthly price in the package choice",
  },
  perYear: {
    id: "web.trial.perYear",
    defaultMessage: "{price} per year, before GST/HST",
    description: "Yearly price in the package choice",
  },
  interval: {
    id: "web.trial.interval",
    defaultMessage: "Billing period",
    description: "Legend of the monthly / yearly choice",
  },
  monthly: { id: "web.trial.monthly", defaultMessage: "Monthly", description: "Option" },
  yearly: { id: "web.trial.yearly", defaultMessage: "Yearly", description: "Option" },
  startTrial: {
    id: "web.trial.startTrial",
    defaultMessage: "Start my trial",
    description: "Trial funnel submit button",
  },
  subscribeSubmit: {
    id: "web.trial.subscribeSubmit",
    defaultMessage: "Create my account and continue to payment",
    description: "Trial funnel submit when the visitor chose 'Subscribe now'",
  },
  sentNextSubscribe: {
    id: "web.trial.sentNextSubscribe",
    defaultMessage:
      "After you sign in, we'll take you to secure payment for the package you chose (Stripe Checkout).",
    description: "What happens after verification when subscribing",
  },
  noPackages: {
    id: "web.trial.noPackages",
    defaultMessage: "Packages are being finalised — you can choose one during your trial.",
    description: "Trial funnel package step when none is on sale",
  },
});
