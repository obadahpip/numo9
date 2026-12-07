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
  newService: {
    id: "practiceServices.new",
    defaultMessage: "New service",
    description: "Button opening the editor for a new service (shortcut N)",
  },
  editorNewTitle: {
    id: "practiceServices.editor.newTitle",
    defaultMessage: "New service",
    description: "Editor drawer title for a new service",
  },
  editorEditTitle: {
    id: "practiceServices.editor.editTitle",
    defaultMessage: "Edit {name}",
    description: "Editor drawer title",
  },
  close: {
    id: "practiceServices.close",
    defaultMessage: "Close",
    description: "Close the drawer",
  },
  fieldName: { id: "practiceServices.field.name", defaultMessage: "Name", description: "Field" },
  fieldCode: { id: "practiceServices.field.code", defaultMessage: "Code", description: "Field" },
  fieldCodeHint: {
    id: "practiceServices.field.codeHint",
    defaultMessage: "Leave empty for the next SVC number.",
    description: "Hint under the service code",
  },
  fieldDescription: {
    id: "practiceServices.field.description",
    defaultMessage: "Description (clients see it)",
    description: "Field",
  },
  fieldCategory: {
    id: "practiceServices.field.category",
    defaultMessage: "Category",
    description: "Field",
  },
  fieldBilling: {
    id: "practiceServices.field.billing",
    defaultMessage: "Billing",
    description: "Field",
  },
  fieldUnit: {
    id: "practiceServices.field.unit",
    defaultMessage: "Unit (employee, slip, hour…)",
    description: "Field: what one unit is when billed per unit",
  },
  fieldTaxCode: {
    id: "practiceServices.field.taxCode",
    defaultMessage: "Tax code (sales codes in force today)",
    description: "Field",
  },
  fieldPrice: {
    id: "practiceServices.field.price",
    defaultMessage: "Price",
    description: "Field: the service's first price, from today",
  },
  fieldPortal: {
    id: "practiceServices.field.portal",
    defaultMessage: "Clients can buy it in the portal",
    description: "Checkbox: portal-visible",
  },
  billing_one_off: {
    id: "practiceServices.billing.oneOff",
    defaultMessage: "One-off",
    description: "Billing type",
  },
  billing_monthly: {
    id: "practiceServices.billing.monthly",
    defaultMessage: "Monthly",
    description: "Billing type",
  },
  billing_quarterly: {
    id: "practiceServices.billing.quarterly",
    defaultMessage: "Quarterly",
    description: "Billing type",
  },
  billing_annual: {
    id: "practiceServices.billing.annual",
    defaultMessage: "Annual",
    description: "Billing type",
  },
  billing_per_unit: {
    id: "practiceServices.billing.perUnit",
    defaultMessage: "Per unit",
    description: "Billing type",
  },
  taxable: { id: "practiceServices.tax.taxable", defaultMessage: "Taxable", description: "Badge" },
  zeroRated: {
    id: "practiceServices.tax.zeroRated",
    defaultMessage: "Zero-rated",
    description: "Badge",
  },
  exempt: { id: "practiceServices.tax.exempt", defaultMessage: "Exempt", description: "Badge" },
  outOfScope: {
    id: "practiceServices.tax.outOfScope",
    defaultMessage: "Out of scope",
    description: "Badge",
  },
  taxCodesLabel: {
    id: "practiceServices.tax.all",
    defaultMessage: "Sales codes",
    description: "Group heading in the tax code picker",
  },
  taxNoMatch: {
    id: "practiceServices.tax.noMatch",
    defaultMessage: "No sales tax code matches.",
    description: "Tax code picker: nothing matches",
  },
  taxExpired: {
    id: "practiceServices.tax.expired",
    defaultMessage: "Not in force today",
    description: "Tax code picker: the chosen code isn't in force today",
  },
  notRegisteredTitle: {
    id: "practiceServices.notRegistered.title",
    defaultMessage: "Not GST/HST-registered",
    description: "Warning in the editor",
  },
  notRegisteredBody: {
    id: "practiceServices.notRegistered.body",
    defaultMessage:
      "Your billing organisation has no GST/HST (RT) registration in force, so services are out of scope: no GST/HST is charged.",
    description: "Warning in the editor",
  },
  deliverables: {
    id: "practiceServices.deliverables.title",
    defaultMessage: "Deliverables checklist",
    description: "Section heading",
  },
  deliverablesHint: {
    id: "practiceServices.deliverables.hint",
    defaultMessage:
      "Each item becomes a task, a document request or a review on the engagements of this service.",
    description: "Section explanation",
  },
  kind_task: { id: "practiceServices.kind.task", defaultMessage: "Task", description: "Kind" },
  kind_document: {
    id: "practiceServices.kind.document",
    defaultMessage: "Document",
    description: "Kind: something the client provides",
  },
  kind_review: {
    id: "practiceServices.kind.review",
    defaultMessage: "Review",
    description: "Kind: a reviewer's sign-off",
  },
  itemKind: {
    id: "practiceServices.deliverables.kind",
    defaultMessage: "Kind of item {n}",
    description: "Accessible name",
  },
  itemLabel: {
    id: "practiceServices.deliverables.label",
    defaultMessage: "Item {n}",
    description: "Accessible name of a checklist item's text",
  },
  itemDays: {
    id: "practiceServices.deliverables.days",
    defaultMessage: "Due days after start, item {n}",
    description: "Accessible name",
  },
  itemRemove: {
    id: "practiceServices.deliverables.remove",
    defaultMessage: "Remove item {n}",
    description: "Accessible name",
  },
  itemUp: {
    id: "practiceServices.deliverables.up",
    defaultMessage: "Move item {n} up",
    description: "Accessible name",
  },
  addItem: {
    id: "practiceServices.deliverables.add",
    defaultMessage: "Add item",
    description: "Adds a checklist item",
  },
  schedule: {
    id: "practiceServices.schedule.title",
    defaultMessage: "Price schedule",
    description: "Section heading",
  },
  scheduleRow: {
    id: "practiceServices.schedule.row",
    defaultMessage: "{price} from {date}",
    description: "A dated price: $375.00 from 2027-01-01",
  },
  scheduleToday: {
    id: "practiceServices.schedule.today",
    defaultMessage: "in force today",
    description: "Marks the price in force today",
  },
  scheduleFuture: {
    id: "practiceServices.schedule.future",
    defaultMessage: "future price",
    description: "Marks a price that hasn't started",
  },
  scheduleWithdraw: {
    id: "practiceServices.schedule.withdraw",
    defaultMessage: "Withdraw the price from {date}",
    description: "Accessible name of the button removing a future price",
  },
  scheduleAdd: {
    id: "practiceServices.schedule.add",
    defaultMessage: "Add a future price",
    description: "Button; open engagements keep their price",
  },
  scheduleAmount: {
    id: "practiceServices.schedule.amount",
    defaultMessage: "New price",
    description: "Field",
  },
  scheduleFrom: {
    id: "practiceServices.schedule.from",
    defaultMessage: "From",
    description: "Field: the first day of the new price",
  },
  scheduleHint: {
    id: "practiceServices.schedule.hint",
    defaultMessage: "Open engagements keep the price they were made at.",
    description: "Hint under the price schedule",
  },
  save: { id: "practiceServices.save", defaultMessage: "Save", description: "Button" },
  saving: { id: "practiceServices.saving", defaultMessage: "Saving…", description: "Button" },
  cancel: { id: "practiceServices.cancel", defaultMessage: "Cancel", description: "Button" },
  saved: {
    id: "practiceServices.saved",
    defaultMessage: "{name} saved.",
    description: "Announcement after saving a service",
  },
  duplicateName: {
    id: "practiceServices.duplicateName",
    defaultMessage: "Another service has the same name — saved anyway.",
    description: "Warning after saving a duplicate name",
  },
  required: {
    id: "practiceServices.required",
    defaultMessage: "Fill in this field.",
    description: "A required field is empty",
  },
  unitRequired: {
    id: "practiceServices.unitRequired",
    defaultMessage: "Say what one unit is (employee, slip, hour…).",
    description: "Per-unit billing without a unit",
  },
  priceInvalid: {
    id: "practiceServices.priceInvalid",
    defaultMessage: "Enter a price of 0.00 or more.",
    description: "Price missing or not an amount",
  },
  unreadable: {
    id: "practiceServices.unreadable",
    defaultMessage: "That isn't an amount.",
    description: "Money input can't read the text",
  },
  cardClientSees: {
    id: "practiceServices.card.clientSees",
    defaultMessage: "Client sees",
    description: "Heading over the live preview of the portal card",
  },
  cardSameAsPortal: {
    id: "practiceServices.card.sameAsPortal",
    defaultMessage: "The same card your clients see in the portal.",
    description: "Note under the preview card",
  },
  cardPerMonth: {
    id: "practiceServices.card.perMonth",
    defaultMessage: "/ month",
    description: "After a monthly price",
  },
  cardPerQuarter: {
    id: "practiceServices.card.perQuarter",
    defaultMessage: "/ quarter",
    description: "After a quarterly price",
  },
  cardPerYear: {
    id: "practiceServices.card.perYear",
    defaultMessage: "/ year",
    description: "After an annual price",
  },
  cardPerUnit: {
    id: "practiceServices.card.perUnit",
    defaultMessage: "/ {unit}",
    description: "After a per-unit price, e.g. / employee",
  },
  cardPlusTax: {
    id: "practiceServices.card.plusTax",
    defaultMessage: "+ tax",
    description: "After a price when GST/HST (or HST, QST) is added at checkout",
  },
  cardBuy: { id: "practiceServices.card.buy", defaultMessage: "Buy", description: "Button" },
  cardContact: {
    id: "practiceServices.card.contact",
    defaultMessage: "Contact your accountant to buy",
    description: "Instead of Buy when the practice can't take online payments yet (P-03-T11)",
  },
  cardArchived: {
    id: "practiceServices.card.archived",
    defaultMessage: "Archived — can't be bought",
    description: "Instead of Buy on an archived service",
  },
  cardNoPrice: {
    id: "practiceServices.card.noPrice",
    defaultMessage: "Price to come",
    description: "A preview before a price is entered",
  },
  cardUntitled: {
    id: "practiceServices.card.untitled",
    defaultMessage: "New service",
    description: "Preview title before a name is typed",
  },
  toastRegion: {
    id: "practiceServices.toast.region",
    defaultMessage: "Notifications ({hotkey})",
    description: "Name of the toast region; hotkey is F8",
  },
  archive: { id: "practiceServices.archive", defaultMessage: "Archive", description: "Button" },
  unarchive: {
    id: "practiceServices.unarchive",
    defaultMessage: "Restore",
    description: "Button bringing an archived service back to the catalogue",
  },
  archived: {
    id: "practiceServices.archived",
    defaultMessage: "{name} archived.",
    description: "Toast after archiving a service",
  },
  restored: {
    id: "practiceServices.restored",
    defaultMessage: "{name} restored.",
    description: "Announcement after undoing an archive",
  },
  undo: { id: "practiceServices.undo", defaultMessage: "Undo", description: "Toast action" },
  undoAlt: {
    id: "practiceServices.undoAlt",
    defaultMessage: "Show archived services and restore it from its editor.",
    description: "How to undo without the toast (screen readers)",
  },
  deleteButton: {
    id: "practiceServices.deleteButton",
    defaultMessage: "Delete…",
    description: "Button",
  },
  deleteTitle: {
    id: "practiceServices.delete.title",
    defaultMessage: "Delete {name}?",
    description: "Delete dialog title",
  },
  deleteBody: {
    id: "practiceServices.delete.body",
    defaultMessage:
      "It leaves your catalogue with its prices. A service on engagements can't be deleted: archive it instead.",
    description: "Delete dialog explanation",
  },
  deleteConfirm: {
    id: "practiceServices.delete.confirm",
    defaultMessage: "Delete service",
    description: "Button confirming the delete",
  },
  deleteRefusedTitle: {
    id: "practiceServices.delete.refusedTitle",
    defaultMessage: "{name} can't be deleted",
    description: "Dialog title when the service is used",
  },
  archiveInstead: {
    id: "practiceServices.delete.archiveInstead",
    defaultMessage: "Archive instead",
    description: "Button in the refused-delete dialog",
  },
  deleted: {
    id: "practiceServices.deleted",
    defaultMessage: "{name} deleted.",
    description: "Announcement after deleting a service",
  },
  shortcuts: {
    id: "practiceServices.shortcuts",
    defaultMessage: "Shortcuts: N new service · / search · Esc close the editor",
    description: "Keyboard hint under the services heading",
  },
});
