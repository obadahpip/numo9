import { defineMessages } from "@/i18n";

/** Strings of the CMS page frame (Q-03-T08 preview banner; Q-03-T13 block renderer). */
export const cmsMessages = defineMessages({
  previewBanner: {
    id: "website.cms.preview.banner",
    defaultMessage:
      "Preview: version {version}, not published yet. Visitors still see the published page.",
    description: "Banner on a CMS page opened from the editor's Preview link",
  },
  previewExit: {
    id: "website.cms.preview.exit",
    defaultMessage: "Leave preview",
    description: "Link that turns preview mode off",
  },
  comparisonYes: {
    id: "website.cms.comparison.yes",
    defaultMessage: "Included",
    description: "Screen-reader text of a ✓ cell in a comparison table",
  },
  comparisonNo: {
    id: "website.cms.comparison.no",
    defaultMessage: "Not included",
    description: "Screen-reader text of a — cell in a comparison table",
  },
  comparisonFeature: {
    id: "website.cms.comparison.feature",
    defaultMessage: "Feature",
    description: "Screen-reader header of the first column of a comparison table",
  },
  pricingFallback: {
    id: "website.cms.pricing.fallback",
    defaultMessage: "See packages and pricing",
    description: "Link shown where the live pricing table goes, when it isn't available",
  },
  productAccounting: {
    id: "website.cms.product.accounting",
    defaultMessage: "Accounting",
    description: "Product name",
  },
  productTax: { id: "website.cms.product.tax", defaultMessage: "Tax", description: "Product name" },
  productPayroll: {
    id: "website.cms.product.payroll",
    defaultMessage: "Payroll",
    description: "Product name",
  },
  productInventory: {
    id: "website.cms.product.inventory",
    defaultMessage: "Inventory",
    description: "Product name",
  },
  productFinance: {
    id: "website.cms.product.finance",
    defaultMessage: "Finance",
    description: "Product name",
  },
  productPractice: {
    id: "website.cms.product.practice",
    defaultMessage: "Practice",
    description: "Product name (free set)",
  },
  productPortal: {
    id: "website.cms.product.portal",
    defaultMessage: "Client portal",
    description: "Product name (free set)",
  },
});
