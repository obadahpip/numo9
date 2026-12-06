import { defineMessages } from "@/i18n";

/** Practice service catalogue (O-01-T10…T15): list, editor drawer, client card, archive. */
export const m = defineMessages({
  title: {
    id: "practiceServices.title",
    defaultMessage: "Services",
    description: "Heading of the practice's service catalogue",
  },
  breadcrumb: {
    id: "practiceServices.breadcrumb",
    defaultMessage: "Services",
    description: "Breadcrumb of the practice's service catalogue",
  },
  intro: {
    id: "practiceServices.intro",
    defaultMessage:
      "What you sell to your clients: price, billing, tax code and the checklist that drives engagements.",
    description: "Explanation under the services heading",
  },
  gridName: {
    id: "practiceServices.grid.name",
    defaultMessage: "Services",
    description: "Accessible name of the services grid",
  },
  search: {
    id: "practiceServices.grid.search",
    defaultMessage: "Search services",
    description: "Placeholder of the services search box",
  },
  results: {
    id: "practiceServices.grid.results",
    defaultMessage: "{shown} of {total, plural, one {# service} other {# services}}",
    description: "Live region after searching the services",
  },
  loading: {
    id: "practiceServices.loading",
    defaultMessage: "Loading services…",
    description: "Services are loading",
  },
  loadFailed: {
    id: "practiceServices.loadFailed",
    defaultMessage: "We couldn't load your services.",
    description: "Services failed to load",
  },
  retry: {
    id: "practiceServices.retry",
    defaultMessage: "Try again",
    description: "Retry loading",
  },
  colService: {
    id: "practiceServices.col.service",
    defaultMessage: "Service",
    description: "Column: service name and code",
  },
  colCategory: {
    id: "practiceServices.col.category",
    defaultMessage: "Category",
    description: "Column",
  },
  colBilling: {
    id: "practiceServices.col.billing",
    defaultMessage: "Billing",
    description: "Column: one-off, monthly, quarterly, annual, per unit",
  },
  colPrice: {
    id: "practiceServices.col.price",
    defaultMessage: "Price today",
    description: "Column: the price in force today",
  },
  colNextPrice: {
    id: "practiceServices.col.nextPrice",
    defaultMessage: "Next price",
    description: "Column: the next dated price",
  },
  colTaxCode: {
    id: "practiceServices.col.taxCode",
    defaultMessage: "Tax code",
    description: "Column",
  },
  colClientSees: {
    id: "practiceServices.col.clientSees",
    defaultMessage: "Client sees",
    description: "Column: portal-visible or internal only",
  },
  noCategory: {
    id: "practiceServices.noCategory",
    defaultMessage: "No category",
    description: "A service without a category",
  },
  perUnit: {
    id: "practiceServices.perUnit",
    defaultMessage: "{price} / {unit}",
    description: "A per-unit price, e.g. $12.00 / employee",
  },
  nextPrice: {
    id: "practiceServices.nextPrice",
    defaultMessage: "{price} from {date}",
    description: "The next dated price, e.g. $375.00 from 2027-01-01",
  },
  noPrice: {
    id: "practiceServices.noPrice",
    defaultMessage: "No price today",
    description: "A service without a price in force today",
  },
  portal: {
    id: "practiceServices.chip.portal",
    defaultMessage: "Portal",
    description: "Chip: clients can buy the service in the portal",
  },
  internal: {
    id: "practiceServices.chip.internal",
    defaultMessage: "Internal only",
    description: "Chip: the service is never offered in the portal",
  },
  archivedChip: {
    id: "practiceServices.chip.archived",
    defaultMessage: "Archived",
    description: "Chip on an archived service",
  },
  showArchived: {
    id: "practiceServices.showArchived",
    defaultMessage: "Show archived ({count})",
    description: "Toggle showing archived services, with how many are hidden",
  },
  emptyTitle: {
    id: "practiceServices.empty.title",
    defaultMessage: "Add your first service",
    description: "Empty state title",
  },
  emptyBody: {
    id: "practiceServices.empty.body",
    defaultMessage:
      "Services are what you sell to your clients: price, billing, tax code and a deliverables checklist that later drives engagements, document requests and tasks.",
    description: "Empty state explanation",
  },
  addStarter: {
    id: "practiceServices.starter.add",
    defaultMessage: "Add the starter set (5)",
    description: "Adds five Canadian practice services in one click",
  },
  addStarterShort: {
    id: "practiceServices.starter.short",
    defaultMessage: "Add starter set",
    description: "Header button adding the starter services the practice doesn't have yet",
  },
  starterAdded: {
    id: "practiceServices.starter.added",
    defaultMessage:
      "{count, plural, =0 {You already have every starter service.} one {# starter service added.} other {# starter services added.}}",
    description: "After adding the starter set",
  },
  failed: {
    id: "practiceServices.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "A change failed without a reason from the server",
  },
  noResults: {
    id: "practiceServices.noResults",
    defaultMessage: "No service matches your search.",
    description: "Search or filters match nothing",
  },
});
