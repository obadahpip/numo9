import { defineMessages } from "@/i18n";

/** The portal's services shop (P-03-T09, T11; wireframes p03-620 … p03-622). */
export const m = defineMessages({
  title: {
    id: "portalServices.title",
    defaultMessage: "Services",
    description: "Heading of the portal's services shop",
  },
  fromPractice: {
    id: "portalServices.fromPractice",
    defaultMessage: "Services from {practice}",
    description: "Heading of one practice's services in the shop",
  },
  intro: {
    id: "portalServices.intro",
    defaultMessage:
      "Bought here, billed by {practice}. Paid by card or pre-authorized debit through Stripe.",
    description: "Explanation under a practice's heading in the shop",
  },
  taxNote: {
    id: "portalServices.taxNote",
    defaultMessage:
      "Prices are before tax. Tax is worked out for your province and shown before you pay.",
    description: "Note under the services about tax",
  },
  loading: {
    id: "portalServices.loading",
    defaultMessage: "Loading services…",
    description: "The shop is loading",
  },
  loadError: {
    id: "portalServices.loadError",
    defaultMessage: "The services couldn't be loaded. Try again in a moment.",
    description: "The shop failed to load",
  },
  empty: {
    id: "portalServices.empty",
    defaultMessage: "Your accountant doesn't sell services in the portal yet.",
    description: "No practice lists services",
  },
  back: {
    id: "portalServices.back",
    defaultMessage: "Services",
    description: "Link back to the shop from a service or a purchase",
  },
  included: {
    id: "portalServices.included",
    defaultMessage: "What's included",
    description: "Heading of the service's deliverables",
  },
  price: { id: "portalServices.price", defaultMessage: "Price", description: "Quote row" },
  taxLine: {
    id: "portalServices.taxLine",
    defaultMessage: "{name} {rate} %",
    description: "Quote row naming a tax: HST 13 %",
  },
  total: { id: "portalServices.total", defaultMessage: "Total", description: "Quote row" },
  buyFor: {
    id: "portalServices.buyFor",
    defaultMessage: "Buy — {total}",
    description: "Button opening Stripe Checkout with the total",
  },
  buying: {
    id: "portalServices.buying",
    defaultMessage: "Opening the secure checkout…",
    description: "While the checkout session is created",
  },
  stripeNote: {
    id: "portalServices.stripeNote",
    defaultMessage: "You'll pay on Stripe's secure page.",
    description: "Under the Buy button",
  },
  engagementNote: {
    id: "portalServices.engagementNote",
    defaultMessage: "An engagement with {practice} starts when the payment clears.",
    description: "Under the Buy button",
  },
  letterTitle: {
    id: "portalServices.letterTitle",
    defaultMessage: "Engagement letter",
    description: "Heading when the practice asks for a signed letter",
  },
  letterBody: {
    id: "portalServices.letterBody",
    defaultMessage:
      "{practice} asks for a signed engagement letter: you'll sign it in the portal after paying.",
    description: "When the practice asks for a signed letter",
  },
  priceChangedTitle: {
    id: "portalServices.priceChanged.title",
    defaultMessage: "Price changed",
    description: "Banner when the price changed since the page loaded",
  },
  priceChangedBody: {
    id: "portalServices.priceChanged.body",
    defaultMessage:
      "{practice} changed this price since you opened the page. The new total is {total}.",
    description: "Banner when the price changed since the page loaded",
  },
  continueAt: {
    id: "portalServices.priceChanged.continue",
    defaultMessage: "Continue at {total}",
    description: "Button confirming the new total",
  },
  cancelled: {
    id: "portalServices.cancelled",
    defaultMessage: "Checkout cancelled. Nothing was charged.",
    description: "Back from Stripe Checkout without paying",
  },
  purchases: {
    id: "portalServices.purchases",
    defaultMessage: "Your purchases",
    description: "Heading of the organisation's purchases",
  },
  noPurchases: {
    id: "portalServices.noPurchases",
    defaultMessage: "Nothing bought yet.",
    description: "No purchases",
  },
  colDate: { id: "portalServices.col.date", defaultMessage: "Date", description: "Column" },
  colService: {
    id: "portalServices.col.service",
    defaultMessage: "Service",
    description: "Column",
  },
  colTotal: { id: "portalServices.col.total", defaultMessage: "Total", description: "Column" },
  colStatus: { id: "portalServices.col.status", defaultMessage: "Status", description: "Column" },
  statusWithEngagement: {
    id: "portalServices.statusWithEngagement",
    defaultMessage: "{status} · {engagement}",
    description: "A purchase's status and the engagement it started: Paid · ENG-0012",
  },
  // ---- outcome pages (wireframe p03-622) ----
  successTitle: {
    id: "portalServices.success.title",
    defaultMessage: "Payment received",
    description: "Purchase paid",
  },
  successBody: {
    id: "portalServices.success.body",
    defaultMessage:
      "You paid {total} to {practice} for {service}. Your receipt is on its way by email.",
    description: "Purchase paid",
  },
  openEngagement: {
    id: "portalServices.success.engagement",
    defaultMessage: "Open engagement {number}",
    description: "Link to the engagement the purchase started",
  },
  billRecorded: {
    id: "portalServices.success.billRecorded",
    defaultMessage: "Bill {number} is recorded in your books and marked paid.",
    description: "The organisation's bill was recorded",
  },
  waitingTitle: {
    id: "portalServices.waiting.title",
    defaultMessage: "Confirming your payment…",
    description: "Back from Stripe, the payment isn't confirmed yet",
  },
  waitingBody: {
    id: "portalServices.waiting.body",
    defaultMessage: "This page updates by itself when Stripe confirms the payment.",
    description: "Back from Stripe, the payment isn't confirmed yet",
  },
  pendingTitle: {
    id: "portalServices.pending.title",
    defaultMessage: "Payment pending",
    description: "PAD debit clearing",
  },
  pendingBody: {
    id: "portalServices.pending.body",
    defaultMessage:
      "Pre-authorized debit takes 3–5 business days. Your engagement starts when it clears; nothing to do now.",
    description: "PAD debit clearing",
  },
  failedTitle: {
    id: "portalServices.failed.title",
    defaultMessage: "Payment didn't go through",
    description: "Purchase failed",
  },
  failedBody: {
    id: "portalServices.failed.body",
    defaultMessage: "Nothing was charged. {reason}",
    description: "Purchase failed",
  },
  expiredTitle: {
    id: "portalServices.expired.title",
    defaultMessage: "Checkout expired",
    description: "Purchase expired",
  },
  expiredBody: {
    id: "portalServices.expired.body",
    defaultMessage:
      "The checkout page closed before payment. Nothing was charged and nothing was created.",
    description: "Purchase expired",
  },
  tryAgain: {
    id: "portalServices.tryAgain",
    defaultMessage: "Try again",
    description: "Back to the service to buy again",
  },
  resumeCheckout: {
    id: "portalServices.resumeCheckout",
    defaultMessage: "Return to checkout",
    description: "Open the still-open Stripe Checkout page",
  },
  notFound: {
    id: "portalServices.notFound",
    defaultMessage: "This purchase doesn't exist or isn't yours to see.",
    description: "Purchase not found",
  },
});
