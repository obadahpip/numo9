import { defineMessages } from "@/i18n";

/**
 * Simple assemblies (H-08-T08): the item's Bill of materials tab — versions, the component
 * grid, the cost roll-up preview and the max-buildable indicator.
 */
export const am = defineMessages({
  tab: {
    id: "inventory.assembly.tab",
    defaultMessage: "Bill of materials",
    description: "Item tab of a tracked item's bill of materials",
  },
  loading: {
    id: "inventory.assembly.loading",
    defaultMessage: "Loading the bill of materials…",
    description: "Status while the tab loads",
  },
  loadFailed: {
    id: "inventory.assembly.loadFailed",
    defaultMessage: "The bill of materials couldn't be loaded. Try again.",
    description: "Load error",
  },
  notTracked: {
    id: "inventory.assembly.notTracked",
    defaultMessage: "Only tracked stock items have a bill of materials.",
    description: "Tab opened on a service or untracked item",
  },
  noBom: {
    id: "inventory.assembly.noBom",
    defaultMessage:
      "{item} has no bill of materials yet. Start one to build it from its components.",
    description: "Empty state of the tab",
  },
  startBom: {
    id: "inventory.assembly.startBom",
    defaultMessage: "Start a bill of materials",
    description: "Button: creates the first draft version",
  },
  version: {
    id: "inventory.assembly.version",
    defaultMessage: "Version",
    description: "Label of the version picker",
  },
  versionOption: {
    id: "inventory.assembly.versionOption",
    defaultMessage: "v{version} · from {date} · {status}",
    description: "A version in the picker",
  },
  statusDraft: {
    id: "inventory.assembly.statusDraft",
    defaultMessage: "Draft",
    description: "Version status",
  },
  statusActive: {
    id: "inventory.assembly.statusActive",
    defaultMessage: "Active",
    description: "Version status",
  },
  statusArchived: {
    id: "inventory.assembly.statusArchived",
    defaultMessage: "Archived",
    description: "Version status",
  },
  usedBy: {
    id: "inventory.assembly.usedBy",
    defaultMessage:
      "{count, plural, =0 {Not used by any build yet} one {Used by # build, kept} other {Used by # builds, kept}}",
    description: "How many builds used the version",
  },
  effectiveFrom: {
    id: "inventory.assembly.effectiveFrom",
    defaultMessage: "Effective from",
    description: "Effective date of a version",
  },
  newVersion: {
    id: "inventory.assembly.newVersion",
    defaultMessage: "New version",
    description: "Button: copies the version into a new draft",
  },
  activate: {
    id: "inventory.assembly.activate",
    defaultMessage: "Activate",
    description: "Button: puts the draft in force from its date",
  },
  archive: {
    id: "inventory.assembly.archive",
    defaultMessage: "Archive",
    description: "Button: takes the version out of force",
  },
  deleteDraft: {
    id: "inventory.assembly.deleteDraft",
    defaultMessage: "Delete draft",
    description: "Button",
  },
  saveDraft: {
    id: "inventory.assembly.saveDraft",
    defaultMessage: "Save draft",
    description: "Button",
  },
  readOnlyHint: {
    id: "inventory.assembly.readOnlyHint",
    defaultMessage:
      "This version is {status}: it is never edited, so the builds made with it keep their bill. Start a new version to change it.",
    description: "Hint above the grid of an active or archived version",
  },
  rulesHint: {
    id: "inventory.assembly.rulesHint",
    defaultMessage:
      "Components are tracked stock items, once each, in their base unit. {item} can't be its own component, and no bill may lead back to it: assemblies are single level.",
    description: "Hint under the grid of a draft",
  },
  gridLabel: {
    id: "inventory.assembly.gridLabel",
    defaultMessage: "Components of version {version}",
    description: "Accessible name of the component grid",
  },
  colComponent: {
    id: "inventory.assembly.colComponent",
    defaultMessage: "Component",
    description: "Grid column",
  },
  colQty: {
    id: "inventory.assembly.colQty",
    defaultMessage: "Qty per unit",
    description: "Grid column: quantity per assembled unit",
  },
  colUnit: {
    id: "inventory.assembly.colUnit",
    defaultMessage: "Unit",
    description: "Grid column: the component's base unit",
  },
  colScrap: {
    id: "inventory.assembly.colScrap",
    defaultMessage: "Scrap %",
    description: "Grid column",
  },
  colGross: {
    id: "inventory.assembly.colGross",
    defaultMessage: "Gross qty",
    description: "Grid column: quantity × (1 + scrap %)",
  },
  colUnitCost: {
    id: "inventory.assembly.colUnitCost",
    defaultMessage: "Unit cost",
    description: "Grid column",
  },
  colLineCost: {
    id: "inventory.assembly.colLineCost",
    defaultMessage: "Line cost",
    description: "Grid column",
  },
  componentLine: {
    id: "inventory.assembly.componentLine",
    defaultMessage: "Component, line {line}",
    description: "Accessible name of a component picker",
  },
  qtyLine: {
    id: "inventory.assembly.qtyLine",
    defaultMessage: "Qty per unit, line {line}",
    description: "Accessible name of a quantity input",
  },
  scrapLine: {
    id: "inventory.assembly.scrapLine",
    defaultMessage: "Scrap %, line {line}",
    description: "Accessible name of a scrap input",
  },
  removeLine: {
    id: "inventory.assembly.removeLine",
    defaultMessage: "Remove line {line}",
    description: "Button removing a component line",
  },
  addComponent: {
    id: "inventory.assembly.addComponent",
    defaultMessage: "Add component",
    description: "Button",
  },
  pickComponent: {
    id: "inventory.assembly.pickComponent",
    defaultMessage: "Choose a tracked stock item",
    description: "Placeholder of the component picker",
  },
  noItems: {
    id: "inventory.assembly.noItems",
    defaultMessage: "No tracked stock item matches.",
    description: "Empty component picker",
  },
  typeTracked: {
    id: "inventory.assembly.typeTracked",
    defaultMessage: "Tracked",
    description: "Item type badge",
  },
  typeGoods: {
    id: "inventory.assembly.typeGoods",
    defaultMessage: "Goods",
    description: "Item type badge",
  },
  typeService: {
    id: "inventory.assembly.typeService",
    defaultMessage: "Service",
    description: "Item type badge",
  },
  trackingBatch: {
    id: "inventory.assembly.trackingBatch",
    defaultMessage: "batch",
    description: "Marker after a batch-tracked component",
  },
  trackingSerial: {
    id: "inventory.assembly.trackingSerial",
    defaultMessage: "serial",
    description: "Marker after a serial-tracked component",
  },
  componentTracked: {
    id: "inventory.assembly.componentTracked",
    defaultMessage: "{component} ({mode})",
    description: "A batch- or serial-tracked component in the grid",
  },
  noLines: {
    id: "inventory.assembly.noLines",
    defaultMessage: "No components yet.",
    description: "Empty grid",
  },
  invalidQty: {
    id: "inventory.assembly.invalidQty",
    defaultMessage: "Line {line}: enter a quantity above zero (six decimals at most).",
    description: "Client check before saving",
  },
  invalidScrap: {
    id: "inventory.assembly.invalidScrap",
    defaultMessage: "Line {line}: scrap is a percentage from 0 to 99.99.",
    description: "Client check before saving",
  },
  missingComponent: {
    id: "inventory.assembly.missingComponent",
    defaultMessage: "Line {line}: choose the component.",
    description: "Client check before saving",
  },
  duplicateComponent: {
    id: "inventory.assembly.duplicateComponent",
    defaultMessage: "{component} is already a component of this version.",
    description: "Client check before saving",
  },
  labourPerUnit: {
    id: "inventory.assembly.labourPerUnit",
    defaultMessage: "Labour / overhead per unit",
    description: "Default labour / overhead amount of a build, per assembled unit",
  },
  absorptionAccount: {
    id: "inventory.assembly.absorptionAccount",
    defaultMessage: "Absorption account",
    description: "Account the labour / overhead is credited to",
  },
  noAccounts: {
    id: "inventory.assembly.noAccounts",
    defaultMessage: "No account matches.",
    description: "Empty account picker",
  },
  saved: {
    id: "inventory.assembly.saved",
    defaultMessage: "Draft saved.",
    description: "Notice",
  },
  activated: {
    id: "inventory.assembly.activated",
    defaultMessage: "Version {version} is active from {date}.",
    description: "Notice",
  },
  archived: {
    id: "inventory.assembly.archived",
    defaultMessage: "Version {version} archived.",
    description: "Notice",
  },
  deleted: {
    id: "inventory.assembly.deleted",
    defaultMessage: "Draft deleted.",
    description: "Notice",
  },
  versionMade: {
    id: "inventory.assembly.versionMade",
    defaultMessage: "Draft v{version} created from v{source}: edit it, then activate it.",
    description: "Notice after New version",
  },
  rollUpTitle: {
    id: "inventory.assembly.rollUpTitle",
    defaultMessage: "Cost roll-up preview",
    description: "Section heading",
  },
  rollUpAt: {
    id: "inventory.assembly.rollUpAt",
    defaultMessage: "{quantity} × {item} at {location} · current costs",
    description: "Subtitle of the roll-up",
  },
  location: {
    id: "inventory.assembly.location",
    defaultMessage: "Location",
    description: "Field",
  },
  quantity: {
    id: "inventory.assembly.quantity",
    defaultMessage: "Quantity",
    description: "Field: assembled units",
  },
  components: {
    id: "inventory.assembly.components",
    defaultMessage: "Components",
    description: "Roll-up line: Σ component costs",
  },
  labour: {
    id: "inventory.assembly.labour",
    defaultMessage: "Labour / overhead",
    description: "Roll-up line",
  },
  total: {
    id: "inventory.assembly.total",
    defaultMessage: "Total",
    description: "Roll-up line",
  },
  unitCost: {
    id: "inventory.assembly.unitCost",
    defaultMessage: "Cost per unit",
    description: "Roll-up line",
  },
  rollUpNote: {
    id: "inventory.assembly.rollUpNote",
    defaultMessage:
      "Roll-up = Σ current cost × qty × (1 + scrap %), plus labour / overhead. A preview: the build posts at the costs on its own date.",
    description: "Explanation under the roll-up",
  },
  rollUpSaved: {
    id: "inventory.assembly.rollUpSaved",
    defaultMessage: "Save the draft to refresh the roll-up with your changes.",
    description: "Hint when the draft has unsaved changes",
  },
  canBuild: {
    id: "inventory.assembly.canBuild",
    defaultMessage: "Can build up to {count} at {location}",
    description: "Max-buildable indicator",
  },
  limitedBy: {
    id: "inventory.assembly.limitedBy",
    defaultMessage: "Limited by {component} ({onHand} on hand)",
    description: "Max-buildable indicator: the limiting component",
  },
  cantBuild: {
    id: "inventory.assembly.cantBuild",
    defaultMessage: "Can't build now",
    description: "Max-buildable indicator: none",
  },
  noneOf: {
    id: "inventory.assembly.noneOf",
    defaultMessage: "Not enough {component} at {location} ({onHand} on hand)",
    description: "Max-buildable indicator: the component that stops it",
  },
  noLimit: {
    id: "inventory.assembly.noLimit",
    defaultMessage: "No stock limit at {location}",
    description: "Max-buildable indicator when every component may be back-ordered",
  },
  noLimitHint: {
    id: "inventory.assembly.noLimitHint",
    defaultMessage: "Every component may be back-ordered.",
    description: "Max-buildable indicator detail",
  },
  noActiveBill: {
    id: "inventory.assembly.noActiveBill",
    defaultMessage: "No active bill",
    description: "Max-buildable indicator: grey",
  },
  noActiveBillHint: {
    id: "inventory.assembly.noActiveBillHint",
    defaultMessage: "Add components and activate a version to build.",
    description: "Max-buildable indicator detail",
  },
  maxHow: {
    id: "inventory.assembly.maxHow",
    defaultMessage:
      "Per component: on hand ÷ gross quantity per unit, in whole units; the lowest wins. Components that may be back-ordered are flagged, not limiting.",
    description: "How max-buildable is computed",
  },
  backorderFlag: {
    id: "inventory.assembly.backorderFlag",
    defaultMessage: "Back-order allowed: {components}",
    description: "Components that don't limit max-buildable",
  },
  maxTitle: {
    id: "inventory.assembly.maxTitle",
    defaultMessage: "Max buildable",
    description: "Accessible name of the indicator",
  },
});
