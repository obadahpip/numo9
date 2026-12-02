import { defineMessages } from "@/i18n";

/**
 * Simple assemblies (H-08-T08, T09): the item's Bill of materials tab — versions, the component
 * grid, the cost roll-up preview and the max-buildable indicator — the build dialog, the item's
 * builds and the unbuild dialog.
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
  // ---- build dialog, builds, unbuild (H-08-T09) ----
  build: {
    id: "inventory.assembly.build",
    defaultMessage: "Build…",
    description: "Button opening the build dialog",
  },
  buildTitle: {
    id: "inventory.assembly.buildTitle",
    defaultMessage: "Build {item}",
    description: "Title of the build dialog",
  },
  buildIntro: {
    id: "inventory.assembly.buildIntro",
    defaultMessage:
      "Posts in one transaction: the components are issued at their cost and the finished goods received at Σ component cost plus labour / overhead.",
    description: "Description of the build dialog",
  },
  assembly: {
    id: "inventory.assembly.assembly",
    defaultMessage: "Assembly",
    description: "Field of the build dialog",
  },
  assemblyVersion: {
    id: "inventory.assembly.assemblyVersion",
    defaultMessage: "{item} · BOM v{version}",
    description: "The assembled item and the version in force on the build date",
  },
  noBillOn: {
    id: "inventory.assembly.noBillOn",
    defaultMessage: "No active bill of materials on {date}: choose another date.",
    description: "No version in force on the build date",
  },
  date: {
    id: "inventory.assembly.date",
    defaultMessage: "Date",
    description: "Field of the build dialog",
  },
  reference: {
    id: "inventory.assembly.reference",
    defaultMessage: "Reference",
    description: "Field of the build dialog",
  },
  componentsTable: {
    id: "inventory.assembly.componentsTable",
    defaultMessage: "Components needed",
    description: "Accessible name of the availability table",
  },
  colNeeded: {
    id: "inventory.assembly.colNeeded",
    defaultMessage: "Needed",
    description: "Column: quantity × gross qty per unit, rounded up",
  },
  colOnHand: {
    id: "inventory.assembly.colOnHand",
    defaultMessage: "On hand",
    description: "Column",
  },
  colCost: {
    id: "inventory.assembly.colCost",
    defaultMessage: "Cost",
    description: "Column",
  },
  colTracking: {
    id: "inventory.assembly.colTracking",
    defaultMessage: "Batches / serials",
    description: "Column",
  },
  colStatus: {
    id: "inventory.assembly.colStatus",
    defaultMessage: "Status",
    description: "Column",
  },
  statusOk: {
    id: "inventory.assembly.statusOk",
    defaultMessage: "OK",
    description: "Availability: enough on hand",
  },
  statusShort: {
    id: "inventory.assembly.statusShort",
    defaultMessage: "Short {qty}",
    description: "Availability: not enough and no back-order (blocks the build)",
  },
  statusBackorder: {
    id: "inventory.assembly.statusBackorder",
    defaultMessage: "Back-order {qty}",
    description: "Availability: not enough, back-order allowed (doesn't block)",
  },
  limitingMark: {
    id: "inventory.assembly.limitingMark",
    defaultMessage: "Limiting",
    description: "Badge on the limiting component",
  },
  trackingFor: {
    id: "inventory.assembly.trackingFor",
    defaultMessage: "Batches / serials of {component}",
    description: "Accessible name of a component's picker cell",
  },
  madeTracking: {
    id: "inventory.assembly.madeTracking",
    defaultMessage: "Batch / serials of the units made",
    description: "Picker of a batch- or serial-tracked assembly",
  },
  fefoNote: {
    id: "inventory.assembly.fefoNote",
    defaultMessage:
      "Batches left unpicked are taken first-expiry-first-out when the build posts; serial numbers must be picked.",
    description: "Note under the availability table",
  },
  labourAmount: {
    id: "inventory.assembly.labourAmount",
    defaultMessage: "Labour / overhead (optional)",
    description: "Field: amount added to the finished goods",
  },
  labourNeedsAccount: {
    id: "inventory.assembly.labourNeedsAccount",
    defaultMessage: "Choose the account the labour / overhead is absorbed into.",
    description: "Client check",
  },
  componentsAtCost: {
    id: "inventory.assembly.componentsAtCost",
    defaultMessage: "Components at cost",
    description: "Preview line",
  },
  finishedGoods: {
    id: "inventory.assembly.finishedGoods",
    defaultMessage: "Finished goods ({quantity} × {unit})",
    description: "Preview line: total cost of the units made",
  },
  invalidQuantity: {
    id: "inventory.assembly.invalidQuantity",
    defaultMessage: "Enter a quantity above zero.",
    description: "Client check",
  },
  invalidLabour: {
    id: "inventory.assembly.invalidLabour",
    defaultMessage: "Enter an amount of zero or more.",
    description: "Client check",
  },
  buildN: {
    id: "inventory.assembly.buildN",
    defaultMessage: "Build {quantity}",
    description: "Primary button of the build dialog",
  },
  cancel: {
    id: "inventory.assembly.cancel",
    defaultMessage: "Cancel",
    description: "Button",
  },
  close: {
    id: "inventory.assembly.close",
    defaultMessage: "Close",
    description: "Dialog close button",
  },
  shortTitle: {
    id: "inventory.assembly.shortTitle",
    defaultMessage: "Not enough stock to build",
    description: "Heading of the 409 refusal",
  },
  shortLine: {
    id: "inventory.assembly.shortLine",
    defaultMessage: "{component}: {onHand} on hand, {needed} needed",
    description: "A short component of the 409 refusal",
  },
  shortHint: {
    id: "inventory.assembly.shortHint",
    defaultMessage: "Reduce the quantity or receive more.",
    description: "Hint under the shortages",
  },
  built: {
    id: "inventory.assembly.built",
    defaultMessage: "Built {number}: {quantity} × {item} at {unit} each.",
    description: "Notice after posting a build",
  },
  buildsTitle: {
    id: "inventory.assembly.buildsTitle",
    defaultMessage: "Builds",
    description: "Section heading: the item's builds",
  },
  noBuilds: {
    id: "inventory.assembly.noBuilds",
    defaultMessage: "No builds yet.",
    description: "Empty builds list",
  },
  colNumber: {
    id: "inventory.assembly.colNumber",
    defaultMessage: "Number",
    description: "Column",
  },
  colDate: {
    id: "inventory.assembly.colDate",
    defaultMessage: "Date",
    description: "Column",
  },
  colQuantity: {
    id: "inventory.assembly.colQuantity",
    defaultMessage: "Qty",
    description: "Column",
  },
  colLocation: {
    id: "inventory.assembly.colLocation",
    defaultMessage: "Location",
    description: "Column",
  },
  colVersion: {
    id: "inventory.assembly.colVersion",
    defaultMessage: "BOM",
    description: "Column: the version used",
  },
  colTotal: {
    id: "inventory.assembly.colTotal",
    defaultMessage: "Total cost",
    description: "Column",
  },
  colActions: {
    id: "inventory.assembly.colActions",
    defaultMessage: "Actions",
    description: "Column",
  },
  versionShort: {
    id: "inventory.assembly.versionShort",
    defaultMessage: "v{version}",
    description: "A version number",
  },
  draftNumber: {
    id: "inventory.assembly.draftNumber",
    defaultMessage: "Draft",
    description: "Number of an unposted build",
  },
  buildPosted: {
    id: "inventory.assembly.buildPosted",
    defaultMessage: "Posted",
    description: "Build status",
  },
  buildReversed: {
    id: "inventory.assembly.buildReversed",
    defaultMessage: "Unbuilt",
    description: "Build status: reversed",
  },
  buildDraft: {
    id: "inventory.assembly.buildDraft",
    defaultMessage: "Draft",
    description: "Build status",
  },
  movementsLink: {
    id: "inventory.assembly.movementsLink",
    defaultMessage: "Movements of {number}",
    description: "Link to the build's stock movements",
  },
  unbuild: {
    id: "inventory.assembly.unbuild",
    defaultMessage: "Unbuild…",
    description: "Button opening the unbuild dialog",
  },
  unbuildTitle: {
    id: "inventory.assembly.unbuildTitle",
    defaultMessage: "Unbuild {number}",
    description: "Title of the unbuild dialog",
  },
  unbuildIntro: {
    id: "inventory.assembly.unbuildIntro",
    defaultMessage:
      "Reverses every movement of the build at the same costs: the components go back to {location}, {quantity} × {item} out, the labour journal reversed. The finished goods must still be on hand.",
    description: "Description of the unbuild dialog",
  },
  reason: {
    id: "inventory.assembly.reason",
    defaultMessage: "Reason",
    description: "Field: why the build is reversed",
  },
  reasonNeeded: {
    id: "inventory.assembly.reasonNeeded",
    defaultMessage: "Give the reason for the unbuild.",
    description: "Client check",
  },
  unbuildConfirm: {
    id: "inventory.assembly.unbuildConfirm",
    defaultMessage: "Unbuild",
    description: "Primary button of the unbuild dialog",
  },
  unbuilt: {
    id: "inventory.assembly.unbuilt",
    defaultMessage: "{number} unbuilt: the components are back at {location}.",
    description: "Notice after an unbuild",
  },
  reversedBecause: {
    id: "inventory.assembly.reversedBecause",
    defaultMessage: "Unbuilt on {date}: {reason}",
    description: "Detail of a reversed build",
  },
  failed: {
    id: "inventory.assembly.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic failure",
  },
});
