import { defineMessages } from "@/i18n";

/** Shared people (HR) labels (M-01): statuses, types, provinces, pay methods. */
export const pm = defineMessages({
  status: {
    id: "people.worker.status",
    defaultMessage:
      "{status, select, draft {Draft} active {Active} on_leave {On leave} terminated {Terminated} other {{status}}}",
    description: "A worker's status (chip text: never colour alone)",
  },
  type: {
    id: "people.worker.type",
    defaultMessage: "{type, select, employee {Employee} contractor {Contractor} other {{type}}}",
    description: "Worker type",
  },
  payMethod: {
    id: "people.worker.payMethod",
    defaultMessage:
      "{method, select, direct_deposit {Direct deposit} cheque {Cheque} other {{method}}}",
    description: "How a worker is paid",
  },
  province: {
    id: "people.worker.province",
    defaultMessage:
      "{code, select, AB {Alberta} BC {British Columbia} MB {Manitoba} NB {New Brunswick} NL {Newfoundland and Labrador} NS {Nova Scotia} NT {Northwest Territories} NU {Nunavut} ON {Ontario} PE {Prince Edward Island} QC {Quebec} SK {Saskatchewan} YT {Yukon} other {{code}}}",
    description: "Province or territory name from its two-letter code",
  },
});

/** The worker list (M-01-T11): tabs, filters, grid, export, empty state, saved views. */
export const wlm = defineMessages({
  title: { id: "people.list.title", defaultMessage: "Employees", description: "Heading" },
  caption: {
    id: "people.list.caption",
    defaultMessage: "Workers",
    description: "Accessible name of the worker grid",
  },
  tabs: {
    id: "people.list.tabs",
    defaultMessage: "Worker type",
    description: "Accessible name of the Employees / Contractors / All tabs",
  },
  tab: {
    id: "people.list.tab",
    defaultMessage:
      "{tab, select, employee {Employees} contractor {Contractors} other {All workers}} ({count, number})",
    description: "Tab with its count",
  },
  add: {
    id: "people.list.add",
    defaultMessage: "New employee",
    description: "Opens the add-employee wizard (keyboard: N)",
  },
  importLink: {
    id: "people.list.import",
    defaultMessage: "Import…",
    description: "Opens the worker import",
  },
  exportCsv: {
    id: "people.list.exportCsv",
    defaultMessage: "Export CSV",
    description: "Downloads the visible columns as CSV (never SIN or bank numbers)",
  },
  exportXlsx: {
    id: "people.list.exportXlsx",
    defaultMessage: "Export Excel",
    description: "Downloads the visible columns as XLSX (never SIN or bank numbers)",
  },
  exportNote: {
    id: "people.list.exportNote",
    defaultMessage: "Exports use the visible columns. SIN and bank numbers are never exported.",
    description: "Hint next to the export buttons",
  },
  search: {
    id: "people.list.search",
    defaultMessage: "Search name or employee no.",
    description: "Placeholder of the search box (keyboard: /)",
  },
  results: {
    id: "people.list.results",
    defaultMessage: "{shown, number} of {total, number} workers",
    description: "Live region: rows shown of the matching workers",
  },
  loading: {
    id: "people.list.loading",
    defaultMessage: "Loading workers…",
    description: "Live region while the list loads",
  },
  statuses: {
    id: "people.list.statuses",
    defaultMessage: "Status",
    description: "Accessible name of the status chips",
  },
  allStatuses: {
    id: "people.list.allStatuses",
    defaultMessage: "Any status",
    description: "Status chip that clears the status filter",
  },
  provinceFilter: {
    id: "people.list.provinceFilter",
    defaultMessage: "Province",
    description: "Label of the province-of-employment filter",
  },
  anyProvince: {
    id: "people.list.anyProvince",
    defaultMessage: "Any province",
    description: "Province filter: no filter",
  },
  showArchived: {
    id: "people.list.showArchived",
    defaultMessage: "Show archived workers",
    description: "Checkbox: list archived workers instead",
  },
  number: { id: "people.list.number", defaultMessage: "Employee no.", description: "Column" },
  name: { id: "people.list.name", defaultMessage: "Name", description: "Column" },
  sortName: {
    id: "people.list.sortName",
    defaultMessage: "{last}, {first}",
    description: "A worker in the list: last name, then preferred (or legal) first name",
  },
  typeColumn: { id: "people.list.type", defaultMessage: "Type", description: "Column" },
  provinceColumn: {
    id: "people.list.province",
    defaultMessage: "Province",
    description: "Column: province of employment",
  },
  hireDate: { id: "people.list.hireDate", defaultMessage: "Hire date", description: "Column" },
  payMethodColumn: {
    id: "people.list.payMethod",
    defaultMessage: "Pay method",
    description: "Column",
  },
  sinColumn: {
    id: "people.list.sin",
    defaultMessage: "SIN",
    description: "Column: the masked SIN (*** *** 286)",
  },
  noSin: {
    id: "people.list.noSin",
    defaultMessage: "None on file",
    description: "SIN column: the worker has no SIN yet",
  },
  statusColumn: { id: "people.list.status", defaultMessage: "Status", description: "Column" },
  email: { id: "people.list.email", defaultMessage: "Email", description: "Column" },
  emptyTitle: {
    id: "people.list.emptyTitle",
    defaultMessage: "No employees yet",
    description: "Empty state title",
  },
  emptyBody: {
    id: "people.list.emptyBody",
    defaultMessage:
      "Add your first employee — it takes about three minutes — or import a spreadsheet of your workers.",
    description: "Empty state body",
  },
  addFirst: {
    id: "people.list.addFirst",
    defaultMessage: "Add first employee",
    description: "Empty state action",
  },
  noResults: {
    id: "people.list.noResults",
    defaultMessage: "No workers match these filters.",
    description: "No results state",
  },
  failed: {
    id: "people.list.failed",
    defaultMessage: "The workers couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "people.list.retry", defaultMessage: "Try again", description: "Retry button" },
  more: { id: "people.list.more", defaultMessage: "Show more", description: "Loads the next page" },
  readOnly: {
    id: "people.list.readOnly",
    defaultMessage: "You can see workers but not change them.",
    description: "Shown to people without hr.worker.edit",
  },
  viewNotSaved: {
    id: "people.list.viewNotSaved",
    defaultMessage: "The view couldn't be saved. Try another name.",
    description: "Saving a view failed",
  },
  keyboardHint: {
    id: "people.list.keyboardHint",
    defaultMessage: "Keys: / search · N new employee · J / K move · Enter open",
    description: "Keyboard shortcuts of the list",
  },
});
