import { defineMessages } from "@/i18n";

/** Locations screen (H-03-T09). Location codes and names are data, never translated. */
export const lm = defineMessages({
  title: { id: "inventory.location.title", defaultMessage: "Locations", description: "Heading" },
  intro: {
    id: "inventory.location.intro",
    defaultMessage:
      "Where you keep stock: warehouses, zones and bins. Drag a location onto another to move it inside; new documents start at the default (★).",
    description: "Lead under the heading",
  },
  search: {
    id: "inventory.location.search",
    defaultMessage: "Search locations",
    description: "Search box (code or name)",
  },
  statusFilter: {
    id: "inventory.location.statusFilter",
    defaultMessage: "Show locations",
    description: "Accessible name of the status chips",
  },
  active: {
    id: "inventory.location.active",
    defaultMessage: "Active {count}",
    description: "Status chip with count",
  },
  archived: {
    id: "inventory.location.archived",
    defaultMessage: "Archived {count}",
    description: "Status chip with count",
  },
  add: { id: "inventory.location.add", defaultMessage: "Add location", description: "Button" },
  addInside: {
    id: "inventory.location.addInside",
    defaultMessage: "Add inside {name}",
    description: "Row action: add a location inside this one",
  },
  addTitle: {
    id: "inventory.location.addTitle",
    defaultMessage: "Add a location",
    description: "Form heading",
  },
  editTitle: {
    id: "inventory.location.editTitle",
    defaultMessage: "Edit {name}",
    description: "Form heading",
  },
  code: { id: "inventory.location.code", defaultMessage: "Code", description: "Field" },
  codeHint: {
    id: "inventory.location.codeHint",
    defaultMessage: "Short and without spaces, e.g. MAIN or MAIN-A-01.",
    description: "Hint under the code field",
  },
  name: { id: "inventory.location.name", defaultMessage: "Name", description: "Field" },
  parent: {
    id: "inventory.location.parent",
    defaultMessage: "Inside",
    description: "Field: the location this one is inside",
  },
  topLevel: {
    id: "inventory.location.topLevel",
    defaultMessage: "Top level (a warehouse or store)",
    description: "Parent option: no parent",
  },
  street: {
    id: "inventory.location.street",
    defaultMessage: "Street address",
    description: "Field",
  },
  city: { id: "inventory.location.city", defaultMessage: "City", description: "Field" },
  province: {
    id: "inventory.location.province",
    defaultMessage: "Province or territory",
    description: "Field",
  },
  postalCode: {
    id: "inventory.location.postalCode",
    defaultMessage: "Postal code",
    description: "Field",
  },
  save: { id: "inventory.location.save", defaultMessage: "Save", description: "Button" },
  cancel: { id: "inventory.location.cancel", defaultMessage: "Cancel", description: "Button" },
  saved: {
    id: "inventory.location.saved",
    defaultMessage: "{code} saved.",
    description: "Status after saving",
  },
  moved: {
    id: "inventory.location.moved",
    defaultMessage: "{code} moved: {path}.",
    description: "Status after dragging a location into another",
  },
  edit: {
    id: "inventory.location.edit",
    defaultMessage: "Edit {name}",
    description: "Row action (accessible name)",
  },
  makeDefault: {
    id: "inventory.location.makeDefault",
    defaultMessage: "Make {name} the default",
    description: "Row action (accessible name)",
  },
  madeDefault: {
    id: "inventory.location.madeDefault",
    defaultMessage: "{name} is now the default location.",
    description: "Status",
  },
  archive: {
    id: "inventory.location.archive",
    defaultMessage: "Archive {name}",
    description: "Row action (accessible name)",
  },
  archivedDone: {
    id: "inventory.location.archivedDone",
    defaultMessage: "{name} archived.",
    description: "Status",
  },
  restore: {
    id: "inventory.location.restore",
    defaultMessage: "Restore {name}",
    description: "Row action (accessible name)",
  },
  restored: {
    id: "inventory.location.restored",
    defaultMessage: "{name} is active again.",
    description: "Status",
  },
  defaultBadge: {
    id: "inventory.location.defaultBadge",
    defaultMessage: "Default",
    description: "Badge next to the default location (with a star)",
  },
  archivedBadge: {
    id: "inventory.location.archivedBadge",
    defaultMessage: "Archived",
    description: "Badge",
  },
  stockSummary: {
    id: "inventory.location.stockSummary",
    defaultMessage: "{qty} on hand · {items, plural, one {# item} other {# items}}",
    description: "Row: units held and items in stock",
  },
  noStock: {
    id: "inventory.location.noStock",
    defaultMessage: "No stock",
    description: "Row: the location holds nothing",
  },
  dragHandle: {
    id: "inventory.location.dragHandle",
    defaultMessage: "Move {name} (drag onto another location)",
    description: "Drag handle (accessible name)",
  },
  dropTop: {
    id: "inventory.location.dropTop",
    defaultMessage: "Drop here to make it a top-level location",
    description: "Drop zone",
  },
  newDefaultTitle: {
    id: "inventory.location.newDefaultTitle",
    defaultMessage: "Choose the new default before archiving {name}",
    description: "Dialog heading",
  },
  newDefault: {
    id: "inventory.location.newDefault",
    defaultMessage: "New default location",
    description: "Field",
  },
  archiveConfirm: {
    id: "inventory.location.archiveConfirm",
    defaultMessage: "Archive",
    description: "Button",
  },
  none: {
    id: "inventory.location.none",
    defaultMessage: "No locations match.",
    description: "Empty state",
  },
  failed: {
    id: "inventory.location.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic error",
  },
  tree: {
    id: "inventory.location.tree",
    defaultMessage: "Location tree",
    description: "Accessible name of the tree",
  },
});
