import { defineMessages } from "@/i18n";

/** Formula Registry admin (H-11-T06), `/o/:org/settings/formulas`. */
export const fm9 = defineMessages({
  title: { id: "formulas.title", defaultMessage: "Formula Registry", description: "Page heading" },
  intro: {
    id: "formulas.intro",
    defaultMessage:
      "The equations Numo9 calculates with — EOQ, safety stock and more. Only an approved version is used; each figure records the version it used.",
    description: "Lead of the Formula Registry page",
  },
  newFormula: { id: "formulas.newFormula", defaultMessage: "New formula", description: "Button" },
  listLabel: { id: "formulas.listLabel", defaultMessage: "Formulas", description: "List heading" },
  statusFilter: {
    id: "formulas.statusFilter",
    defaultMessage: "Status",
    description: "Filter label",
  },
  allStatuses: {
    id: "formulas.allStatuses",
    defaultMessage: "All statuses",
    description: "Filter option",
  },
  status: {
    id: "formulas.status",
    defaultMessage:
      "{status, select, draft {Draft} approved {Approved} retired {Retired} other {{status}}}",
    description: "Status badge of a formula version",
  },
  scope: {
    id: "formulas.scope",
    defaultMessage:
      "{scope, select, platform {Numo9} practice {Practice: {owner}} organisation {This organisation} other {{scope}}}",
    description: "Who a formula version belongs to",
  },
  inUse: {
    id: "formulas.inUse",
    defaultMessage: "In use",
    description: "Badge: the version used for figures today",
  },
  versionLabel: {
    id: "formulas.versionLabel",
    defaultMessage: "v{version}",
    description: "Version number",
  },
  colKey: { id: "formulas.colKey", defaultMessage: "Key", description: "Column" },
  colName: { id: "formulas.colName", defaultMessage: "Name", description: "Column" },
  colVersion: { id: "formulas.colVersion", defaultMessage: "Version", description: "Column" },
  colStatus: { id: "formulas.colStatus", defaultMessage: "Status", description: "Column" },
  colOwner: {
    id: "formulas.colOwner",
    defaultMessage: "Level",
    description: "Column: platform, practice or organisation",
  },
  colEffective: {
    id: "formulas.colEffective",
    defaultMessage: "Effective from",
    description: "Column",
  },
  open: {
    id: "formulas.open",
    defaultMessage: "Open {key} v{version}",
    description: "Accessible name of a list row button",
  },
  empty: { id: "formulas.empty", defaultMessage: "No formulas match.", description: "Empty state" },
  loadFailed: {
    id: "formulas.loadFailed",
    defaultMessage: "The formulas couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "formulas.retry", defaultMessage: "Try again", description: "Button" },
  defaultNote: {
    id: "formulas.defaultNote",
    defaultMessage: "Numo9 default — replace with client formula",
    description: "Label of Numo9's seeded default formulas",
  },
  expression: {
    id: "formulas.expression",
    defaultMessage: "Formula",
    description: "Field: the expression",
  },
  expressionHelp: {
    id: "formulas.expressionHelp",
    defaultMessage: "Numbers, inputs, + − × ÷ (* /), powers (**) and the functions {functions}.",
    description: "Help text under the expression field",
  },
  highlighted: {
    id: "formulas.highlighted",
    defaultMessage: "Formula with highlighting",
    description: "Accessible label of the highlighted preview",
  },
  unknownNames: {
    id: "formulas.unknownNames",
    defaultMessage: "Not declared as inputs: {names}",
    description: "Warning under the expression",
  },
  inputs: { id: "formulas.inputs", defaultMessage: "Inputs", description: "Section heading" },
  inputName: {
    id: "formulas.inputName",
    defaultMessage: "Name",
    description: "Inputs column: variable",
  },
  inputLabel: { id: "formulas.inputLabel", defaultMessage: "Label", description: "Inputs column" },
  inputUnit: { id: "formulas.inputUnit", defaultMessage: "Unit", description: "Inputs column" },
  inputMin: { id: "formulas.inputMin", defaultMessage: "Min", description: "Inputs column" },
  inputMax: { id: "formulas.inputMax", defaultMessage: "Max", description: "Inputs column" },
  inputAboveMin: {
    id: "formulas.inputAboveMin",
    defaultMessage: "Above min",
    description: "Inputs column: strictly greater than the minimum",
  },
  inputSample: {
    id: "formulas.inputSample",
    defaultMessage: "Sample",
    description: "Inputs column: value for the test run",
  },
  inputField: {
    id: "formulas.inputField",
    defaultMessage: "{field} of input {n}",
    description: "Accessible name of an input schema cell",
  },
  addInput: { id: "formulas.addInput", defaultMessage: "Add input", description: "Button" },
  removeInput: {
    id: "formulas.removeInput",
    defaultMessage: "Remove input {n}",
    description: "Button",
  },
  outputUnit: { id: "formulas.outputUnit", defaultMessage: "Result unit", description: "Field" },
  effectiveFrom: {
    id: "formulas.effectiveFrom",
    defaultMessage: "Effective from",
    description: "Field",
  },
  sourceNote: {
    id: "formulas.sourceNote",
    defaultMessage: "Source",
    description: "Field: where the formula comes from",
  },
  key: { id: "formulas.key", defaultMessage: "Key", description: "Field: e.g. inventory.eoq" },
  name: { id: "formulas.name", defaultMessage: "Name", description: "Field" },
  description: { id: "formulas.description", defaultMessage: "Description", description: "Field" },
  author: {
    id: "formulas.author",
    defaultMessage: "Written by {name}",
    description: "Author line",
  },
  approvedBy: {
    id: "formulas.approvedBy",
    defaultMessage: "Approved by {name} on {date}",
    description: "Approval line",
  },
  approvedBySystem: {
    id: "formulas.approvedBySystem",
    defaultMessage: "Approved by Numo9 on {date}",
    description: "Approval line of a seeded default",
  },
  edit: { id: "formulas.edit", defaultMessage: "Edit draft", description: "Button" },
  newVersion: {
    id: "formulas.newVersion",
    defaultMessage: "New version",
    description: "Button: start a draft from this version",
  },
  approve: { id: "formulas.approve", defaultMessage: "Approve", description: "Button" },
  retire: { id: "formulas.retire", defaultMessage: "Retire", description: "Button" },
  approveHint: {
    id: "formulas.approveHint",
    defaultMessage: "Another person must approve a version you wrote.",
    description: "Why Approve is not offered to the author",
  },
  check: {
    id: "formulas.check",
    defaultMessage: "Verify",
    description: "Button: validate the draft on its samples",
  },
  checkResult: {
    id: "formulas.checkResult",
    defaultMessage: "Valid. On the samples it gives {value} {unit}.",
    description: "Result of the check",
  },
  unused: {
    id: "formulas.unused",
    defaultMessage: "Declared but not used: {names}",
    description: "Check warning",
  },
  save: { id: "formulas.save", defaultMessage: "Save draft", description: "Button" },
  cancel: { id: "formulas.cancel", defaultMessage: "Cancel", description: "Button" },
  editorTitleNew: {
    id: "formulas.editorTitleNew",
    defaultMessage: "New formula",
    description: "Editor heading",
  },
  editorTitle: {
    id: "formulas.editorTitle",
    defaultMessage: "Draft {key} v{version}",
    description: "Editor heading",
  },
  editorTitleFrom: {
    id: "formulas.editorTitleFrom",
    defaultMessage: "New version of {key}",
    description: "Editor heading",
  },
  saved: { id: "formulas.saved", defaultMessage: "Draft saved.", description: "Status" },
  approvedDone: {
    id: "formulas.approvedDone",
    defaultMessage: "{key} v{version} approved.",
    description: "Status",
  },
  retiredDone: {
    id: "formulas.retiredDone",
    defaultMessage: "{key} v{version} retired.",
    description: "Status",
  },
  console: {
    id: "formulas.console",
    defaultMessage: "Test console",
    description: "Section heading",
  },
  consoleIntro: {
    id: "formulas.consoleIntro",
    defaultMessage: "Try the formula on your own numbers; nothing is saved.",
    description: "Lead of the test console",
  },
  consoleInput: {
    id: "formulas.consoleInput",
    defaultMessage: "{label} ({name}, {unit})",
    description: "Label of a test input",
  },
  run: { id: "formulas.run", defaultMessage: "Run test", description: "Button" },
  result: {
    id: "formulas.result",
    defaultMessage: "Result: {value} {unit}",
    description: "Test result",
  },
  history: {
    id: "formulas.history",
    defaultMessage: "Version history",
    description: "Section heading",
  },
  compare: {
    id: "formulas.compare",
    defaultMessage: "Compare with",
    description: "Select label: version to diff against",
  },
  noCompare: {
    id: "formulas.noCompare",
    defaultMessage: "Choose a version",
    description: "Select placeholder",
  },
  diffTitle: {
    id: "formulas.diffTitle",
    defaultMessage: "Changes from v{from} to v{to}",
    description: "Diff heading",
  },
  diffNone: {
    id: "formulas.diffNone",
    defaultMessage: "No differences in the formula, inputs or unit.",
    description: "Diff empty",
  },
  diffAdded: {
    id: "formulas.diffAdded",
    defaultMessage: "added",
    description: "Diff: token added (screen readers)",
  },
  diffRemoved: {
    id: "formulas.diffRemoved",
    defaultMessage: "removed",
    description: "Diff: token removed (screen readers)",
  },
  inputChange: {
    id: "formulas.inputChange",
    defaultMessage:
      "Input {name}: {change, select, added {added} removed {removed} other {changed ({fields})}}",
    description: "Diff line for an input",
  },
  fieldChange: {
    id: "formulas.fieldChange",
    defaultMessage: "{field}: {before} → {after}",
    description: "Diff line for a field",
  },
  keyPlaceholder: {
    id: "formulas.keyPlaceholder",
    defaultMessage: "e.g. inventory.eoq",
    description: "Placeholder of the key field",
  },
  historyMeta: {
    id: "formulas.historyMeta",
    defaultMessage: "{level} · from {date}",
    description: "History line: level and effective date",
  },
  articleLabel: {
    id: "formulas.articleLabel",
    defaultMessage: "{key} v{version}",
    description: "Accessible name of a version's detail",
  },
  detailHeading: {
    id: "formulas.detailHeading",
    defaultMessage: "{name} · {key} v{version}",
    description: "Heading of a version's detail",
  },
  none: { id: "formulas.none", defaultMessage: "—", description: "No value" },
  minValue: {
    id: "formulas.minValue",
    defaultMessage: "{exclusive, select, true {above {min}} other {at least {min}}}",
    description: "Minimum of an input",
  },
  meta: {
    id: "formulas.meta",
    defaultMessage: "Result unit: {unit} · Effective from {date}",
    description: "Facts line of a version",
  },
  close: { id: "formulas.close", defaultMessage: "Close", description: "Button" },
});
