import { defineMessages } from "@/i18n";

/** Sheets workspace (L-01): formula bar, grid, tabs, status bar, autosave, list. */
export const sm = defineMessages({
  nameBox: {
    id: "sheets.formulaBar.nameBox",
    defaultMessage: "Cell",
    description: "Label of the name box showing the active cell (B3) or range (B3:D9)",
  },
  formula: {
    id: "sheets.formulaBar.formula",
    defaultMessage: "Formula",
    description: "Label of the formula bar input",
  },
  functions: {
    id: "sheets.formulaBar.functions",
    defaultMessage: "Functions",
    description: "Label of the function suggestions list",
  },
  suggestionsHelp: {
    id: "sheets.formulaBar.suggestionsHelp",
    defaultMessage: "↑ ↓ choose · Tab or Enter insert · Esc close",
    description: "Keyboard help under the function suggestions",
  },
  argumentHint: {
    id: "sheets.formulaBar.argumentHint",
    defaultMessage: "{name} — {about}",
    description: "The current argument and its explanation, e.g. 'col — which column…'",
  },
  workspace: {
    id: "sheets.workspace.title",
    defaultMessage: "Sheet",
    description: "Fallback page title of a working paper while it loads",
  },
  backToList: {
    id: "sheets.workspace.backToList",
    defaultMessage: "Sheets list",
    description: "Link back to the list of sheets",
  },
  loadFailed: {
    id: "sheets.workspace.loadFailed",
    defaultMessage: "The sheet couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "sheets.retry", defaultMessage: "Try again", description: "Button" },
  toolbar: {
    id: "sheets.toolbar.label",
    defaultMessage: "Sheet tools",
    description: "Accessible name of the toolbar above the grid",
  },
  undo: { id: "sheets.toolbar.undo", defaultMessage: "Undo", description: "Button (Ctrl+Z)" },
  redo: { id: "sheets.toolbar.redo", defaultMessage: "Redo", description: "Button (Ctrl+Y)" },
  format: {
    id: "sheets.toolbar.format",
    defaultMessage: "Number format",
    description: "Label of the number format picker",
  },
  formatGeneral: { id: "sheets.format.general", defaultMessage: "General", description: "Format" },
  formatNumber: { id: "sheets.format.number", defaultMessage: "Number", description: "Format" },
  formatCurrency: {
    id: "sheets.format.currency",
    defaultMessage: "Currency",
    description: "Format",
  },
  formatPercent: { id: "sheets.format.percent", defaultMessage: "Percent", description: "Format" },
  formatDate: { id: "sheets.format.date", defaultMessage: "Date", description: "Format" },
  formatText: { id: "sheets.format.text", defaultMessage: "Text", description: "Format" },
  corner: {
    id: "sheets.grid.corner",
    defaultMessage: "Rows and columns",
    description: "Accessible name of the grid's top-left corner",
  },
  editCell: {
    id: "sheets.grid.editCell",
    defaultMessage: "Edit {cell}",
    description: "Accessible name of the in-cell editor, e.g. 'Edit B3'",
  },
  tabs: {
    id: "sheets.tabs.label",
    defaultMessage: "Tabs",
    description: "Accessible name of the tab list under the grid",
  },
  saving: { id: "sheets.save.saving", defaultMessage: "Saving…", description: "Save state" },
  pending: {
    id: "sheets.save.pending",
    defaultMessage: "Changes not saved yet",
    description: "Save state while edits wait for the next autosave",
  },
  savedAgo: {
    id: "sheets.save.savedAgo",
    defaultMessage: "Saved · {seconds, plural, =0 {just now} one {# s ago} other {# s ago}}",
    description: "Save state after an autosave",
  },
  savedMinutes: {
    id: "sheets.save.savedMinutes",
    defaultMessage: "Saved · {minutes} min ago",
    description: "Save state after an autosave, minutes",
  },
  allSaved: {
    id: "sheets.save.allSaved",
    defaultMessage: "All changes saved",
    description: "Save state",
  },
  offline: {
    id: "sheets.save.offline",
    defaultMessage: "Offline — {count, plural, one {# change} other {# changes}} kept, retrying",
    description: "Save state when the server can't be reached",
  },
  conflicts: {
    id: "sheets.save.conflicts",
    defaultMessage:
      "{count, plural, one {# conflict} other {# conflicts}} — review the outlined cells",
    description: "Save state when someone else saved the same cells",
  },
  saveRefused: {
    id: "sheets.save.refused",
    defaultMessage: "Not saved: {reason}",
    description: "Save state when the server refused the changes",
  },
  readOnly: {
    id: "sheets.save.readOnly",
    defaultMessage: "Read-only",
    description: "Save state of a read-only sheet",
  },
  conflictTitle: {
    id: "sheets.conflict.title",
    defaultMessage: "{name} changed {cell} first",
    description: "Conflict panel title",
  },
  conflictSomeone: {
    id: "sheets.conflict.someone",
    defaultMessage: "Someone",
    description: "Conflict panel: the other person when the name is unknown",
  },
  conflictTheirs: {
    id: "sheets.conflict.theirs",
    defaultMessage: "Theirs: {value}",
    description: "Conflict panel: the other person's saved value",
  },
  conflictMine: {
    id: "sheets.conflict.mine",
    defaultMessage: "Yours (not saved): {value}",
    description: "Conflict panel: your value",
  },
  keepMine: { id: "sheets.conflict.keepMine", defaultMessage: "Keep mine", description: "Button" },
  useTheirs: {
    id: "sheets.conflict.useTheirs",
    defaultMessage: "Use theirs",
    description: "Button",
  },
  conflictCell: {
    id: "sheets.conflict.cell",
    defaultMessage: "Conflict: {name} saved this cell first",
    description: "Screen-reader description of a conflicting cell",
  },
  circular: {
    id: "sheets.error.circular",
    defaultMessage: "Circular reference: {path}",
    description: "Reason of #CIRC with the cell path, e.g. 'A1 → B1 → A1'",
  },
  errorReason: {
    id: "sheets.error.reason",
    defaultMessage:
      "{code, select, ref {Refers to a tab that doesn't exist or a cell outside the sheet} div0 {Divides by zero} name {Unknown function} na {No match found} num {The number is out of range} value {A value has the wrong type} error {The formula can't be read} other {Error}}",
    description: "Reason of a formula error, by error code",
  },
  sum: { id: "sheets.status.sum", defaultMessage: "Sum {value}", description: "Status bar" },
  average: {
    id: "sheets.status.average",
    defaultMessage: "Average {value}",
    description: "Status bar",
  },
  count: { id: "sheets.status.count", defaultMessage: "Count {value}", description: "Status bar" },
  statusBar: {
    id: "sheets.status.label",
    defaultMessage: "Selection summary",
    description: "Accessible name of the status bar",
  },
  pasted: {
    id: "sheets.paste.done",
    defaultMessage: "Pasted {count, plural, one {# cell} other {# cells}}",
    description: "Announcement after a paste",
  },
  pasteClipped: {
    id: "sheets.paste.clipped",
    defaultMessage:
      "Pasted {count, plural, one {# cell} other {# cells}}; the rest falls outside the sheet",
    description: "Announcement after a paste that didn't fit",
  },
  addTab: { id: "sheets.tabs.add", defaultMessage: "Add tab", description: "Button (+)" },
  newTabName: {
    id: "sheets.tabs.newName",
    defaultMessage: "Sheet{number}",
    description: "Name of a new tab, e.g. Sheet2 (Excel's default)",
  },
  tabActions: {
    id: "sheets.tabs.actions",
    defaultMessage: "Actions for tab {name}",
    description: "Accessible name of the tab menu button",
  },
  renameTab: { id: "sheets.tabs.rename", defaultMessage: "Rename…", description: "Tab menu item" },
  moveLeft: {
    id: "sheets.tabs.moveLeft",
    defaultMessage: "Move left",
    description: "Tab menu item",
  },
  moveRight: {
    id: "sheets.tabs.moveRight",
    defaultMessage: "Move right",
    description: "Tab menu item",
  },
  deleteTab: {
    id: "sheets.tabs.delete",
    defaultMessage: "Delete tab…",
    description: "Tab menu item",
  },
  tabName: {
    id: "sheets.tabs.name",
    defaultMessage: "Tab name",
    description: "Label of the tab rename field",
  },
  deleteTitle: {
    id: "sheets.tabs.deleteTitle",
    defaultMessage: "Delete “{name}”?",
    description: "Delete tab dialog title",
  },
  deleteReferences: {
    id: "sheets.tabs.deleteReferences",
    defaultMessage:
      "{count, plural, =0 {No formula on other tabs refers to it.} one {# formula on other tabs refers to it and will show '#'REF!:} other {# formulas on other tabs refer to it and will show '#'REF!:}}",
    description: "Delete tab dialog: formulas that will break",
  },
  deleteConfirm: {
    id: "sheets.tabs.deleteConfirm",
    defaultMessage: "Delete tab",
    description: "Button",
  },
  lastTab: {
    id: "sheets.tabs.last",
    defaultMessage: "A workbook keeps at least one tab.",
    description: "Why the last tab can't be deleted",
  },
  cancel: { id: "sheets.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "sheets.close", defaultMessage: "Close", description: "Button" },
  save: { id: "sheets.saveButton", defaultMessage: "Save", description: "Button" },
  freeze: {
    id: "sheets.freeze.label",
    defaultMessage: "Freeze",
    description: "Freeze panes picker",
  },
  freezeChoose: {
    id: "sheets.freeze.choose",
    defaultMessage: "Freeze panes…",
    description: "Freeze picker placeholder",
  },
  freezeNone: {
    id: "sheets.freeze.none",
    defaultMessage: "No frozen panes",
    description: "Freeze option",
  },
  freezeRow: { id: "sheets.freeze.row", defaultMessage: "1 row", description: "Freeze option" },
  freezeRows: {
    id: "sheets.freeze.rows",
    defaultMessage: "Up to row {row}",
    description: "Freeze option: rows above the current cell",
  },
  freezeCol: {
    id: "sheets.freeze.col",
    defaultMessage: "1 column",
    description: "Freeze option",
  },
  freezeCols: {
    id: "sheets.freeze.cols",
    defaultMessage: "Up to column {col}",
    description: "Freeze option: columns before the current cell",
  },
  frozenState: {
    id: "sheets.freeze.state",
    defaultMessage:
      "{rows, plural, =0 {} one {# row} other {# rows}}{both, select, yes { · } other {}}{cols, plural, =0 {} one {# column} other {# columns}} frozen",
    description: "What is frozen, e.g. '1 row · 1 column frozen'",
  },
  comment: {
    id: "sheets.comment.button",
    defaultMessage: "Comment",
    description: "Toolbar button (Shift+F2)",
  },
  commentTitle: {
    id: "sheets.comment.title",
    defaultMessage: "Comment on {cell}",
    description: "Comment dialog title",
  },
  commentText: {
    id: "sheets.comment.text",
    defaultMessage: "Comment",
    description: "Label of the comment text field",
  },
  commentBy: {
    id: "sheets.comment.by",
    defaultMessage: "{name} · {when}",
    description: "Who wrote the comment and when",
  },
  deleteComment: {
    id: "sheets.comment.delete",
    defaultMessage: "Delete comment",
    description: "Button",
  },
  tabFailed: {
    id: "sheets.tabs.failed",
    defaultMessage: "The tab couldn't be changed: {reason}",
    description: "Error after a refused tab change",
  },
  listTitle: { id: "sheets.list.title", defaultMessage: "Sheets", description: "Page title" },
  newSheet: { id: "sheets.list.new", defaultMessage: "New sheet", description: "Button" },
  search: {
    id: "sheets.list.search",
    defaultMessage: "Search by name",
    description: "Search box of the sheets list",
  },
  period: { id: "sheets.list.period", defaultMessage: "Period", description: "Filter / column" },
  tag: { id: "sheets.list.tag", defaultMessage: "Tag", description: "Filter" },
  tags: { id: "sheets.list.tags", defaultMessage: "Tags", description: "Column / field" },
  template: {
    id: "sheets.list.template",
    defaultMessage: "From template",
    description: "Filter / column: the template a sheet was made from",
  },
  anyTag: { id: "sheets.list.anyTag", defaultMessage: "Any tag", description: "Filter option" },
  anyTemplate: {
    id: "sheets.list.anyTemplate",
    defaultMessage: "Any",
    description: "Template filter option",
  },
  blankSheet: {
    id: "sheets.list.blank",
    defaultMessage: "Blank sheet",
    description: "Template filter option / cell: made without a template",
  },
  name: { id: "sheets.list.name", defaultMessage: "Name", description: "Column / field" },
  tabsCount: { id: "sheets.list.tabsCount", defaultMessage: "Tabs", description: "Column" },
  updated: { id: "sheets.list.updated", defaultMessage: "Updated", description: "Column" },
  updatedBy: {
    id: "sheets.list.updatedBy",
    defaultMessage: "{when} · {name}",
    description: "When and by whom a sheet was last changed",
  },
  periodRange: {
    id: "sheets.list.periodRange",
    defaultMessage: "{start} – {end}",
    description: "A sheet's period",
  },
  listCount: {
    id: "sheets.list.count",
    defaultMessage: "{shown, plural, one {# sheet} other {# sheets}}",
    description: "Number of sheets listed",
  },
  empty: {
    id: "sheets.list.empty",
    defaultMessage: "No sheets yet",
    description: "Empty state title",
  },
  emptyBody: {
    id: "sheets.list.emptyBody",
    defaultMessage:
      "Working papers live here, next to the books: lead schedules, reconciliations, notes.",
    description: "Empty state text",
  },
  noMatch: {
    id: "sheets.list.noMatch",
    defaultMessage: "No sheet matches these filters.",
    description: "No results",
  },
  clearFilters: {
    id: "sheets.list.clearFilters",
    defaultMessage: "Clear filters",
    description: "Button",
  },
  listFailed: {
    id: "sheets.list.failed",
    defaultMessage: "The sheets couldn't be loaded.",
    description: "Error state",
  },
  periodStart: {
    id: "sheets.list.periodStart",
    defaultMessage: "Period from",
    description: "Field",
  },
  periodEnd: { id: "sheets.list.periodEnd", defaultMessage: "Period to", description: "Field" },
  tagsHelp: {
    id: "sheets.list.tagsHelp",
    defaultMessage: "Separate tags with commas, e.g. Year-end, Bank",
    description: "Help of the tags field",
  },
  create: { id: "sheets.list.create", defaultMessage: "Create", description: "Button" },
  createFailed: {
    id: "sheets.list.createFailed",
    defaultMessage: "The sheet couldn't be created.",
    description: "Error",
  },
  announceCell: {
    id: "sheets.a11y.cell",
    defaultMessage: "{cell}, {value}",
    description: "Screen-reader announcement of the active cell: address and value",
  },
  announceFormula: {
    id: "sheets.a11y.formula",
    defaultMessage: "{cell}, {value}, formula {formula}",
    description: "Screen-reader announcement of the active cell with its formula",
  },
  announceEmpty: {
    id: "sheets.a11y.empty",
    defaultMessage: "{cell}, empty",
    description: "Screen-reader announcement of an empty active cell",
  },
  announceRange: {
    id: "sheets.a11y.range",
    defaultMessage: "{range} selected, {count, plural, one {# cell} other {# cells}}",
    description: "Screen-reader announcement of a selected range",
  },
});
