import { defineMessages, type MessageDescriptor } from "@/i18n";

/** The keyboard shortcuts sheet (L-01-T16): the same table as docs/user-guide/sheets.md. */
const k = defineMessages({
  title: {
    id: "sheets.keys.title",
    defaultMessage: "Keyboard shortcuts",
    description: "Dialog title and toolbar button (Ctrl+/)",
  },
  keysColumn: { id: "sheets.keys.keys", defaultMessage: "Keys", description: "Column" },
  actionColumn: { id: "sheets.keys.action", defaultMessage: "Action", description: "Column" },
  arrows: { id: "sheets.keys.arrows", defaultMessage: "Arrow keys", description: "Keys" },
  arrowsDo: { id: "sheets.keys.arrowsDo", defaultMessage: "Move one cell", description: "Action" },
  shiftArrows: {
    id: "sheets.keys.shiftArrows",
    defaultMessage: "Shift + arrow keys",
    description: "Keys",
  },
  shiftArrowsDo: {
    id: "sheets.keys.shiftArrowsDo",
    defaultMessage: "Extend the selection",
    description: "Action",
  },
  ctrlArrows: {
    id: "sheets.keys.ctrlArrows",
    defaultMessage: "Ctrl + arrow keys",
    description: "Keys",
  },
  ctrlArrowsDo: {
    id: "sheets.keys.ctrlArrowsDo",
    defaultMessage: "Jump to the edge of the data",
    description: "Action",
  },
  tab: { id: "sheets.keys.tab", defaultMessage: "Tab / Shift+Tab", description: "Keys" },
  tabDo: { id: "sheets.keys.tabDo", defaultMessage: "Move right / left", description: "Action" },
  enter: { id: "sheets.keys.enter", defaultMessage: "Enter / Shift+Enter", description: "Keys" },
  enterDo: {
    id: "sheets.keys.enterDo",
    defaultMessage: "Move down / up (while editing: save and move)",
    description: "Action",
  },
  home: { id: "sheets.keys.home", defaultMessage: "Home / Ctrl+Home", description: "Keys" },
  homeDo: {
    id: "sheets.keys.homeDo",
    defaultMessage: "Start of the row / cell A1",
    description: "Action",
  },
  end: { id: "sheets.keys.end", defaultMessage: "End / Ctrl+End", description: "Keys" },
  endDo: {
    id: "sheets.keys.endDo",
    defaultMessage: "Last filled cell of the row / of the sheet",
    description: "Action",
  },
  page: { id: "sheets.keys.page", defaultMessage: "Page Up / Page Down", description: "Keys" },
  pageDo: {
    id: "sheets.keys.pageDo",
    defaultMessage: "One screen up / down",
    description: "Action",
  },
  selectAll: { id: "sheets.keys.selectAll", defaultMessage: "Ctrl+A", description: "Keys" },
  selectAllDo: {
    id: "sheets.keys.selectAllDo",
    defaultMessage: "Select the whole sheet",
    description: "Action",
  },
  type: { id: "sheets.keys.type", defaultMessage: "Type", description: "Keys" },
  typeDo: {
    id: "sheets.keys.typeDo",
    defaultMessage: "Replace the cell's content",
    description: "Action",
  },
  f2: { id: "sheets.keys.f2", defaultMessage: "F2 / Esc", description: "Keys" },
  f2Do: {
    id: "sheets.keys.f2Do",
    defaultMessage: "Edit the cell / cancel the edit",
    description: "Action",
  },
  clear: { id: "sheets.keys.clear", defaultMessage: "Delete / Backspace", description: "Keys" },
  clearDo: {
    id: "sheets.keys.clearDo",
    defaultMessage: "Clear the selected cells (formats and comments stay)",
    description: "Action",
  },
  clipboard: {
    id: "sheets.keys.clipboard",
    defaultMessage: "Ctrl+C / Ctrl+X / Ctrl+V",
    description: "Keys",
  },
  clipboardDo: {
    id: "sheets.keys.clipboardDo",
    defaultMessage: "Copy / cut / paste (also from Excel and Google Sheets)",
    description: "Action",
  },
  undo: { id: "sheets.keys.undo", defaultMessage: "Ctrl+Z / Ctrl+Y", description: "Keys" },
  undoDo: {
    id: "sheets.keys.undoDo",
    defaultMessage: "Undo / redo (100 steps)",
    description: "Action",
  },
  comment: { id: "sheets.keys.comment", defaultMessage: "Shift+F2", description: "Keys" },
  commentDo: {
    id: "sheets.keys.commentDo",
    defaultMessage: "Comment on the cell",
    description: "Action",
  },
  tabs: {
    id: "sheets.keys.tabs",
    defaultMessage: "Ctrl+Page Up / Ctrl+Page Down",
    description: "Keys",
  },
  tabsDo: {
    id: "sheets.keys.tabsDo",
    defaultMessage: "Previous / next tab",
    description: "Action",
  },
  help: { id: "sheets.keys.help", defaultMessage: "Ctrl+/", description: "Keys" },
  helpDo: {
    id: "sheets.keys.helpDo",
    defaultMessage: "This list of shortcuts",
    description: "Action",
  },
  mac: {
    id: "sheets.keys.mac",
    defaultMessage: "On a Mac, use ⌘ instead of Ctrl.",
    description: "Note under the shortcuts table",
  },
});

export const KEYS_MESSAGES = k;

export const SHORTCUTS: readonly [MessageDescriptor, MessageDescriptor][] = [
  [k.arrows, k.arrowsDo],
  [k.shiftArrows, k.shiftArrowsDo],
  [k.ctrlArrows, k.ctrlArrowsDo],
  [k.tab, k.tabDo],
  [k.enter, k.enterDo],
  [k.home, k.homeDo],
  [k.end, k.endDo],
  [k.page, k.pageDo],
  [k.selectAll, k.selectAllDo],
  [k.type, k.typeDo],
  [k.f2, k.f2Do],
  [k.clear, k.clearDo],
  [k.clipboard, k.clipboardDo],
  [k.undo, k.undoDo],
  [k.comment, k.commentDo],
  [k.tabs, k.tabsDo],
  [k.help, k.helpDo],
];
