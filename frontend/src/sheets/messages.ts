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
});
