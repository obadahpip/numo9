import { defineMessages } from "@/i18n";

/** The client portal's Account section: package panel (O-05-T09) and notification settings (O-05-T17). */
export const pa = defineMessages({
  title: {
    id: "portalAccount.title",
    defaultMessage: "Account",
    description: "Heading of the Account section",
  },
  tabs: {
    id: "portalAccount.tabs",
    defaultMessage: "Account sections",
    description: "Accessible name of the Account tabs",
  },
  tabPackage: {
    id: "portalAccount.tabPackage",
    defaultMessage: "Your package",
    description: "Tab: the Numo9 package panel",
  },
  tabNotifications: {
    id: "portalAccount.tabNotifications",
    defaultMessage: "Notifications",
    description: "Tab: notification settings",
  },
  packageTitle: {
    id: "portalAccount.packageTitle",
    defaultMessage: "Your Numo9 package",
    description: "Heading of the package panel",
  },
  noPackage: {
    id: "portalAccount.noPackage",
    defaultMessage: "No package chosen yet",
    description: "When the organisation has no package",
  },
  founding: {
    id: "portalAccount.founding",
    defaultMessage: "Founding organisation #{number}",
    description: "Founding badge text",
  },
  foundingHelp: {
    id: "portalAccount.foundingHelp",
    defaultMessage: "One of the first organisations on Numo9: every product included.",
    description: "Founding badge explanation",
  },
  stateTrial: {
    id: "portalAccount.stateTrial",
    defaultMessage: "Free trial — {days, plural, one {# day} other {# days}} left",
    description: "Subscription state: trial with days left",
  },
  stateActive: {
    id: "portalAccount.stateActive",
    defaultMessage: "Active",
    description: "Subscription state",
  },
  statePastDue: {
    id: "portalAccount.statePastDue",
    defaultMessage: "Payment failed — update it by {date}",
    description: "Subscription state: grace period",
  },
  stateReadOnly: {
    id: "portalAccount.stateReadOnly",
    defaultMessage: "Read-only",
    description: "Subscription state: read-only organisation",
  },
  stateDemo: {
    id: "portalAccount.stateDemo",
    defaultMessage: "Demo",
    description: "Subscription state: demo organisation",
  },
  renews: {
    id: "portalAccount.renews",
    defaultMessage: "Renews on {date}",
    description: "Renewal date",
  },
  ends: {
    id: "portalAccount.ends",
    defaultMessage: "Ends on {date}",
    description: "End date when cancelled at period end",
  },
  trialEnds: {
    id: "portalAccount.trialEnds",
    defaultMessage: "Trial ends on {date}",
    description: "Trial end date",
  },
  priceMonth: {
    id: "portalAccount.priceMonth",
    defaultMessage: "{amount} a month",
    description: "Price per month",
  },
  priceYear: {
    id: "portalAccount.priceYear",
    defaultMessage: "{amount} a year",
    description: "Price per year",
  },
  nextChange: {
    id: "portalAccount.nextChange",
    defaultMessage: "Changes to {package} on {date}",
    description: "A scheduled package change",
  },
  productsTitle: {
    id: "portalAccount.productsTitle",
    defaultMessage: "Products",
    description: "Heading of the product / feature matrix",
  },
  included: {
    id: "portalAccount.included",
    defaultMessage: "Included",
    description: "Product or feature included in the package",
  },
  notIncluded: {
    id: "portalAccount.notIncluded",
    defaultMessage: "Not included",
    description: "Product or feature not in the package",
  },
  readOnlyProduct: {
    id: "portalAccount.readOnlyProduct",
    defaultMessage: "Read-only (kept from an earlier package)",
    description: "A product kept for reading after a downgrade",
  },
  inPackages: {
    id: "portalAccount.inPackages",
    defaultMessage: "In {packages}",
    description: "Which offered packages include a product",
  },
  freeSet: {
    id: "portalAccount.freeSet",
    defaultMessage: "Always included",
    description: "A free product set (Practice, Client portal)",
  },
  featuresOf: {
    id: "portalAccount.featuresOf",
    defaultMessage: "What {product} includes",
    description: "Summary of a product's feature list (expandable)",
  },
  compare: {
    id: "portalAccount.compare",
    defaultMessage: "Compare packages",
    description: "Link to the package comparison",
  },
  invoicesTitle: {
    id: "portalAccount.invoicesTitle",
    defaultMessage: "Numo9 invoices",
    description: "Heading of the platform invoices",
  },
  invoiceRow: {
    id: "portalAccount.invoiceRow",
    defaultMessage: "{number} · {date} · {amount}",
    description: "A Numo9 invoice",
  },
  invoicePdf: {
    id: "portalAccount.invoicePdf",
    defaultMessage: "PDF of {number}",
    description: "Link to an invoice PDF",
  },
  noInvoices: {
    id: "portalAccount.noInvoices",
    defaultMessage: "No Numo9 invoices yet.",
    description: "Empty platform invoices",
  },
  manage: {
    id: "portalAccount.manage",
    defaultMessage: "Manage billing",
    description: "Link to the full billing settings",
  },
  forbiddenTitle: {
    id: "portalAccount.forbiddenTitle",
    defaultMessage: "Only an owner sees the Numo9 package",
    description: "Panel when the person isn't an owner",
  },
  forbiddenBody: {
    id: "portalAccount.forbiddenBody",
    defaultMessage: "Ask the organisation's owner about the package and its invoices.",
    description: "Panel body",
  },
  loadFailed: {
    id: "portalAccount.loadFailed",
    defaultMessage: "Your package couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "portalAccount.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "portalAccount.loading",
    defaultMessage: "Loading…",
    description: "Loading status",
  },
  featureYes: {
    id: "portalAccount.featureYes",
    defaultMessage: "{feature} — included",
    description: "A feature of the package that is included",
  },
  featureNo: {
    id: "portalAccount.featureNo",
    defaultMessage: "{feature} — not included",
    description: "A feature that is not in the package",
  },
  whenPrice: {
    id: "portalAccount.whenPrice",
    defaultMessage: "{when} · {price}",
    description: "Renewal / end date followed by the price",
  },
  notificationsTitle: {
    id: "portalAccount.notificationsTitle",
    defaultMessage: "Notifications",
    description: "Heading of the notification settings",
  },
  notificationsIntro: {
    id: "portalAccount.notificationsIntro",
    defaultMessage:
      "Choose what reaches you, in the app and by email. Security and payment problems always do.",
    description: "Under the heading",
  },
  colEvent: {
    id: "portalAccount.colEvent",
    defaultMessage: "What",
    description: "Column: event type",
  },
  colInApp: {
    id: "portalAccount.colInApp",
    defaultMessage: "In the app",
    description: "Column: in-app notifications",
  },
  colEmail: {
    id: "portalAccount.colEmail",
    defaultMessage: "By email",
    description: "Column: email notifications",
  },
  inAppFor: {
    id: "portalAccount.inAppFor",
    defaultMessage: "{event} in the app",
    description: "Accessible name of the in-app switch",
  },
  emailFor: {
    id: "portalAccount.emailFor",
    defaultMessage: "{event} by email",
    description: "Accessible name of the email switch",
  },
  saved: {
    id: "portalAccount.saved",
    defaultMessage: "Saved.",
    description: "Status after a change",
  },
  saveFailed: {
    id: "portalAccount.saveFailed",
    defaultMessage: "The change couldn't be saved.",
    description: "Error after a change",
  },
  notificationsFailed: {
    id: "portalAccount.notificationsFailed",
    defaultMessage: "Your notification settings couldn't be loaded.",
    description: "Error state",
  },
});
