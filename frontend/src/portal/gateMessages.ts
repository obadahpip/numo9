import { defineMessages } from "@/i18n";

/** The client portal's gate panels (O-05-T14) and state banners (O-05-T15). */
export const pq = defineMessages({
  title: {
    id: "portalGate.title",
    defaultMessage: "{product} isn't in your package",
    description: "Gate panel heading: the product that includes the section",
  },
  titleUnknown: {
    id: "portalGate.titleUnknown",
    defaultMessage: "This isn't in your package",
    description: "Gate panel heading when the product isn't known",
  },
  bodyPackages: {
    id: "portalGate.bodyPackages",
    defaultMessage: "It's part of {product}, included in {packages}. Your package: {current}.",
    description: "Gate panel text naming the packages and the current one",
  },
  bodyNoCurrent: {
    id: "portalGate.bodyNoCurrent",
    defaultMessage: "It's part of {product}, included in {packages}.",
    description: "Gate panel text without a current package",
  },
  bodyProduct: {
    id: "portalGate.bodyProduct",
    defaultMessage: "It's part of {product}.",
    description: "Gate panel text without packages",
  },
  compare: {
    id: "portalGate.compare",
    defaultMessage: "Compare packages",
    description: "Gate panel link to the package comparison",
  },
  yourPackage: {
    id: "portalGate.yourPackage",
    defaultMessage: "See your package",
    description: "Gate panel link to the portal's package panel",
  },
  tileGated: {
    id: "portalGate.tileGated",
    defaultMessage: "In {packages}",
    description: "Gated KPI tile: packages that include it",
  },
  bannerTrial: {
    id: "portalGate.bannerTrial",
    defaultMessage:
      "Free trial — {days, plural, =0 {ends today} one {# day left} other {# days left}}. Your data stays yours; choose a package to keep everything.",
    description: "Trial banner",
  },
  bannerGrace: {
    id: "portalGate.bannerGrace",
    defaultMessage: "Your Numo9 payment failed. Update it by {date} to keep making changes.",
    description: "Grace-period banner",
  },
  bannerReadOnly: {
    id: "portalGate.bannerReadOnly",
    defaultMessage:
      "Your organisation is read-only: you can still view and export everything. {reason}",
    description: "Read-only banner",
  },
  reasonTrialEnded: {
    id: "portalGate.reasonTrialEnded",
    defaultMessage: "The free trial ended — choose a package to make changes again.",
    description: "Read-only reason: trial ended",
  },
  reasonPaymentFailed: {
    id: "portalGate.reasonPaymentFailed",
    defaultMessage: "The payment failed — pay to make changes again.",
    description: "Read-only reason: payment failed",
  },
  reasonCancelled: {
    id: "portalGate.reasonCancelled",
    defaultMessage: "The subscription was cancelled — reactivate it to make changes again.",
    description: "Read-only reason: cancelled",
  },
  reasonOther: {
    id: "portalGate.reasonOther",
    defaultMessage: "Ask the owner to reactivate the subscription.",
    description: "Read-only reason: other",
  },
  actionChoose: {
    id: "portalGate.actionChoose",
    defaultMessage: "Choose a package",
    description: "Banner action",
  },
  actionPay: {
    id: "portalGate.actionPay",
    defaultMessage: "Update payment",
    description: "Banner action",
  },
  actionAccount: {
    id: "portalGate.actionAccount",
    defaultMessage: "See your package",
    description: "Banner action for people who can't pay",
  },
  export: {
    id: "portalGate.export",
    defaultMessage: "Export your data",
    description: "Read-only banner action: exports stay open",
  },
});
