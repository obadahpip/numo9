import { defineMessages } from "@/i18n";

/** Packages & Pricing copy (Q-01-T11) — original wording; prices and names come from U-02. */
export const pricingMessages = defineMessages({
  eyebrow: { id: "web.pricing.eyebrow", defaultMessage: "Pricing", description: "Eyebrow" },
  title: {
    id: "web.pricing.title",
    defaultMessage: "Packages and prices",
    description: "Pricing page heading and browser tab title",
  },
  packagesHeading: {
    id: "web.pricing.packagesHeading",
    defaultMessage: "Choose a package",
    description:
      "Screen-reader heading of the package cards section (distinct from the page title, so the two regions have different names)",
  },
  lead: {
    id: "web.pricing.lead",
    defaultMessage:
      "Pick the products your business needs. Every package includes Practice tools and the client portal, and accountants never pay.",
    description: "Pricing page intro",
  },
  billing: {
    id: "web.pricing.billing",
    defaultMessage: "Billing period",
    description: "Accessible name of the monthly / yearly toggle",
  },
  monthly: { id: "web.pricing.monthly", defaultMessage: "Monthly", description: "Toggle option" },
  yearly: { id: "web.pricing.yearly", defaultMessage: "Yearly", description: "Toggle option" },
  beforeTax: {
    id: "web.pricing.beforeTax",
    defaultMessage: "Prices in Canadian dollars, before GST/HST.",
    description: "Note under prices: amounts exclude sales tax",
  },
  perMonth: {
    id: "web.pricing.perMonth",
    defaultMessage: "per month",
    description: "Unit after a monthly price",
  },
  perYear: {
    id: "web.pricing.perYear",
    defaultMessage: "per year",
    description: "Unit after a yearly price",
  },
  notYearly: {
    id: "web.pricing.notYearly",
    defaultMessage: "Sold monthly only",
    description: "Package card when there is no yearly price",
  },
  notMonthly: {
    id: "web.pricing.notMonthly",
    defaultMessage: "Sold yearly only",
    description: "Package card when there is no monthly price",
  },
  save: {
    id: "web.pricing.save",
    defaultMessage: "Save {percent} with yearly billing",
    description: "Yearly saving versus 12 monthly payments; {percent} is formatted, e.g. 17 %",
  },
  nextPrice: {
    id: "web.pricing.nextPrice",
    defaultMessage: "From {date}: {price}",
    description: "Scheduled price change on a package card",
  },
  founding: {
    id: "web.pricing.foundingBadge",
    defaultMessage: "Founding offer",
    description: "Badge on packages eligible for the founding offer",
  },
  includes: {
    id: "web.pricing.includes",
    defaultMessage: "Includes",
    description: "Before the list of products in a package",
  },
  free: {
    id: "web.pricing.free",
    defaultMessage: "{products} — free in every package",
    description:
      "Free product sets line; {products} is a list such as 'Practice and Client portal'",
  },
  users: {
    id: "web.pricing.users",
    defaultMessage: "{count, plural, one {Up to # user} other {Up to # users}}",
    description: "User limit of a package",
  },
  unlimitedUsers: {
    id: "web.pricing.unlimitedUsers",
    defaultMessage: "Unlimited users",
    description: "Package without a user limit",
  },
  startTrial: {
    id: "web.pricing.startTrial",
    defaultMessage: "Start free trial",
    description: "Package card primary button",
  },
  startTrialWith: {
    id: "web.pricing.startTrialWith",
    defaultMessage: "Start free trial with {package}",
    description: "Accessible name of a package card's trial button",
  },
  subscribe: {
    id: "web.pricing.subscribe",
    defaultMessage: "Subscribe now",
    description: "Package card secondary button (pay now with Stripe Checkout)",
  },
  subscribeTo: {
    id: "web.pricing.subscribeTo",
    defaultMessage: "Subscribe now to {package}",
    description: "Accessible name of a package card's subscribe button",
  },
  packagesNav: {
    id: "web.pricing.packagesNav",
    defaultMessage: "Packages",
    description: "Accessible name of the sticky package selector (phones)",
  },
  noPackages: {
    id: "web.pricing.noPackages",
    defaultMessage: "Packages are being finalised. Contact us for current prices.",
    description: "Pricing page when the catalogue has no package for sale",
  },
  matrixTitle: {
    id: "web.pricing.matrixTitle",
    defaultMessage: "Compare every feature",
    description: "Feature matrix heading",
  },
  matrixLead: {
    id: "web.pricing.matrixLead",
    defaultMessage: "The same list you see inside Numo9. Open a product to see its features.",
    description: "Feature matrix intro",
  },
  feature: { id: "web.pricing.feature", defaultMessage: "Feature", description: "Matrix column" },
  included: {
    id: "web.pricing.included",
    defaultMessage: "Included in {package}",
    description: "Screen-reader text of a matrix check mark",
  },
  notIncluded: {
    id: "web.pricing.notIncluded",
    defaultMessage: "Not in {package}",
    description: "Screen-reader text of a matrix dash",
  },
  featureCount: {
    id: "web.pricing.featureCount",
    defaultMessage: "{count, plural, one {# feature} other {# features}}",
    description: "Number of features in a product group of the matrix",
  },
  expandAll: {
    id: "web.pricing.expandAll",
    defaultMessage: "Open all",
    description: "Matrix: open every product group",
  },
  collapseAll: {
    id: "web.pricing.collapseAll",
    defaultMessage: "Close all",
    description: "Matrix: close every product group",
  },
  readOnly: {
    id: "web.pricing.readOnly",
    defaultMessage: "view",
    description: "Small tag on read-only features in the matrix",
  },
  faqTitle: { id: "web.pricing.faqTitle", defaultMessage: "Questions", description: "FAQ heading" },
  faqTaxQ: {
    id: "web.pricing.faq.taxQ",
    defaultMessage: "Are prices before GST/HST?",
    description: "FAQ question",
  },
  faqTaxA: {
    id: "web.pricing.faq.taxA",
    defaultMessage:
      "Yes. Prices are in Canadian dollars before GST/HST (and QST in Quebec). The tax for your province is added on your invoice.",
    description: "FAQ answer",
  },
  faqSwitchQ: {
    id: "web.pricing.faq.switchQ",
    defaultMessage: "Can I change packages later?",
    description: "FAQ question",
  },
  faqSwitchA: {
    id: "web.pricing.faq.switchA",
    defaultMessage:
      "Yes, from Settings › Subscription. Moving up applies right away with a prorated charge; your books stay exactly as they are.",
    description: "FAQ answer",
  },
  faqTrialQ: {
    id: "web.pricing.faq.trialQ",
    defaultMessage: "What happens after the 30-day trial?",
    description: "FAQ question",
  },
  faqTrialA: {
    id: "web.pricing.faq.trialA",
    defaultMessage:
      "The trial includes every product. Before it ends we remind you; choose a package to keep going. If you don't, your organisation becomes read-only — nothing is deleted.",
    description: "FAQ answer",
  },
  faqAccountantsQ: {
    id: "web.pricing.faq.accountantsQ",
    defaultMessage: "Do accountants pay?",
    description: "FAQ question",
  },
  faqAccountantsA: {
    id: "web.pricing.faq.accountantsA",
    defaultMessage:
      "No. Practices and their staff are always free. Each client organisation chooses and pays for its own package.",
    description: "FAQ answer",
  },
  faqFoundingQ: {
    id: "web.pricing.faq.foundingQ",
    defaultMessage: "What is the founding offer?",
    description: "FAQ question",
  },
  faqFoundingA: {
    id: "web.pricing.faq.foundingA",
    defaultMessage:
      "The first {total} organisations that pay for a founding package get every product. The counter on this page is the live number of places left.",
    description: "FAQ answer",
  },
});
