import { defineMessages } from "@/i18n";

/** Ledger values in sheets (L-02): Insert ledger value, drill-down, stale indicator. */
export const lm = defineMessages({
  insert: {
    id: "sheets.ledger.insert",
    defaultMessage: "Insert ledger value",
    description: "Toolbar button opening the dialog that writes a GL formula",
  },
  title: {
    id: "sheets.ledger.title",
    defaultMessage: "Insert ledger value in {cell}",
    description: "Dialog title; cell = B3",
  },
  kind: { id: "sheets.ledger.kind", defaultMessage: "Value", description: "Radio group label" },
  kindMovement: {
    id: "sheets.ledger.kindMovement",
    defaultMessage: "Movement between two dates (GL)",
    description: "Radio option",
  },
  kindBalance: {
    id: "sheets.ledger.kindBalance",
    defaultMessage: "Balance at a date (GLBAL)",
    description: "Radio option",
  },
  kindRange: {
    id: "sheets.ledger.kindRange",
    defaultMessage: "Trial balance of a range of codes (TB)",
    description: "Radio option",
  },
  account: { id: "sheets.ledger.account", defaultMessage: "Account", description: "Field label" },
  chooseAccount: {
    id: "sheets.ledger.chooseAccount",
    defaultMessage: "Search by code or name",
    description: "Account picker placeholder",
  },
  noAccounts: {
    id: "sheets.ledger.noAccounts",
    defaultMessage: "No account matches",
    description: "Account picker empty state",
  },
  low: { id: "sheets.ledger.low", defaultMessage: "From code", description: "Field label" },
  high: { id: "sheets.ledger.high", defaultMessage: "To code", description: "Field label" },
  period: { id: "sheets.ledger.period", defaultMessage: "Dates", description: "Field label" },
  preset: {
    id: "sheets.ledger.preset",
    defaultMessage:
      "{preset, select, this_month {This month} last_month {Last month} this_year {This calendar year} last_year {Last calendar year} other {Custom dates}}",
    description: "Date preset option",
  },
  from: { id: "sheets.ledger.from", defaultMessage: "From", description: "Date field" },
  to: { id: "sheets.ledger.to", defaultMessage: "To", description: "Date field" },
  asOf: { id: "sheets.ledger.asOf", defaultMessage: "As of", description: "Date field" },
  book: { id: "sheets.ledger.book", defaultMessage: "Book", description: "Radio group label" },
  bookOption: {
    id: "sheets.ledger.bookOption",
    defaultMessage:
      "{book, select, tax {Tax book} both {Lines common to both books} other {Accounting book}}",
    description: "Book radio option",
  },
  preview: {
    id: "sheets.ledger.preview",
    defaultMessage: "Formula",
    description: "Label of the formula preview",
  },
  incomplete: {
    id: "sheets.ledger.incomplete",
    defaultMessage: "Choose an account and valid dates (the first date can't be after the last).",
    description: "Shown while the dialog can't build a formula",
  },
  accountsFailed: {
    id: "sheets.ledger.accountsFailed",
    defaultMessage: "The accounts couldn't be loaded.",
    description: "Error in the dialog",
  },
  insertButton: {
    id: "sheets.ledger.insertButton",
    defaultMessage: "Insert",
    description: "Button",
  },
  cancel: { id: "sheets.ledger.cancel", defaultMessage: "Cancel", description: "Button" },
  linked: {
    id: "sheets.ledger.linked",
    defaultMessage: "Ledger value",
    description: "Description of a cell whose formula reads the ledger",
  },
  drill: {
    id: "sheets.ledger.drill",
    defaultMessage: "Account transactions",
    description: "Toolbar link opening the transactions behind the active ledger cell",
  },
  drillAbout: {
    id: "sheets.ledger.drillAbout",
    defaultMessage: "Open the transactions behind {cell} ({account})",
    description: "Accessible name of the drill-down link",
  },
  stale: {
    id: "sheets.ledger.stale",
    defaultMessage:
      "The ledger changed since these values were computed: {count, plural, one {# ledger cell is} other {# ledger cells are}} out of date.",
    description: "Stale indicator above the grid",
  },
  staleCell: {
    id: "sheets.ledger.staleCell",
    defaultMessage: "Out of date — Refresh all",
    description: "Description of a stale ledger cell",
  },
  refresh: { id: "sheets.ledger.refresh", defaultMessage: "Refresh all", description: "Button" },
  refreshing: {
    id: "sheets.ledger.refreshing",
    defaultMessage: "Refreshing…",
    description: "Button while refreshing",
  },
  refreshed: {
    id: "sheets.ledger.refreshed",
    defaultMessage: "Ledger values refreshed.",
    description: "Announcement",
  },
  refreshFailed: {
    id: "sheets.ledger.refreshFailed",
    defaultMessage: "The ledger values couldn't be refreshed.",
    description: "Error",
  },
  noAccess: {
    id: "sheets.ledger.noAccess",
    defaultMessage: "You don't have access to this ledger figure",
    description: "Reason of a #NOACCESS cell",
  },
});
