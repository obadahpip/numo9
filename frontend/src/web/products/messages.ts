import { defineMessages } from "@/i18n";

/** Product pages (Q-01-T10) — frame copy; the page copy itself comes from the CMS. */
export const productMessages = defineMessages({
  overviewTitle: {
    id: "web.productPages.overviewTitle",
    defaultMessage: "Products",
    description: "Browser tab title of the products overview page",
  },
  overviewHeading: {
    id: "web.productPages.overviewHeading",
    defaultMessage: "Five products. One set of books.",
    description: "Heading of the products overview page",
  },
  overviewLead: {
    id: "web.productPages.overviewLead",
    defaultMessage:
      "Pick the products your business needs today and add more later. Every product posts to the same ledger, so nothing is keyed twice.",
    description: "Intro of the products overview page",
  },
  explore: {
    id: "web.productPages.explore",
    defaultMessage: "Explore {product}",
    description: "Link text on a product tile; {product} is the product name",
  },
  otherProducts: {
    id: "web.productPages.otherProducts",
    defaultMessage: "Works with the rest of Numo9",
    description: "Heading of the other-products section at the foot of a product page",
  },
  fallbackLead: {
    id: "web.productPages.fallbackLead",
    defaultMessage:
      "{line}. Try it free for 30 days with your own books, or open the demo company first.",
    description:
      "Lead of a product page when its CMS copy is unavailable; {line} is the product's one-line summary",
  },
  canDo: {
    id: "web.productPages.canDo",
    defaultMessage: "What you can do",
    description: "Heading over the list of the product's features on its page",
  },
  allFeatures: {
    id: "web.productPages.allFeatures",
    defaultMessage: "See all {count} features",
    description: "Link from a product page to the pricing page's feature list (count is 2 or more)",
  },
  startTrial: {
    id: "web.productPages.startTrial",
    defaultMessage: "Start free trial",
    description: "Primary call to action on a product page",
  },
  seePackages: {
    id: "web.productPages.seePackages",
    defaultMessage: "See packages",
    description: "Secondary call to action on a product page: the pricing page",
  },
  ctaTitle: {
    id: "web.productPages.ctaTitle",
    defaultMessage: "Start with your own books",
    description: "Closing call-to-action band heading on a product page",
  },
  ctaBody: {
    id: "web.productPages.ctaBody",
    defaultMessage: "30 days free, every product included. No card needed to start.",
    description: "Closing call-to-action band text on a product page",
  },
});
