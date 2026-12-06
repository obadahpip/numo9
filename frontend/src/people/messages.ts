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

/** The employee profile (M-01-T12): header, tabs, sections, fields, stubs, status actions. */
export const prm = defineMessages({
  loading: {
    id: "people.profile.loading",
    defaultMessage: "Loading the employee…",
    description: "Profile loading state",
  },
  failed: {
    id: "people.profile.failed",
    defaultMessage: "The employee couldn't be loaded.",
    description: "Profile error state",
  },
  notFound: {
    id: "people.profile.notFound",
    defaultMessage: "There's no such employee in this organisation.",
    description: "Profile 404 state",
  },
  meta: {
    id: "people.profile.meta",
    defaultMessage: "{number} · {type} · {province} · hired {hired}",
    description: "Line under the name: employee no., type, province of employment, hire date",
  },
  tabs: {
    id: "people.profile.tabs",
    defaultMessage: "Employee record",
    description: "Accessible name of the profile tabs",
  },
  tab: {
    id: "people.profile.tab",
    defaultMessage:
      "{tab, select, overview {Overview} job {Job & pay} tax {Tax} benefits {Benefits} bank {Bank} leave {Leave} documents {Documents} payHistory {Pay history} audit {Audit} onboarding {Onboarding} other {{tab}}}",
    description: "Profile tab names (keyboard Alt+1 … Alt+9; Onboarding, the 10th, has none)",
  },
  save: { id: "people.profile.save", defaultMessage: "Save", description: "Save (Ctrl+S)" },
  saving: { id: "people.profile.saving", defaultMessage: "Saving…", description: "Busy" },
  saved: { id: "people.profile.saved", defaultMessage: "Saved.", description: "Live region" },
  discard: {
    id: "people.profile.discard",
    defaultMessage: "Discard",
    description: "Throws away unsaved changes",
  },
  saveFailed: {
    id: "people.profile.saveFailed",
    defaultMessage: "The changes weren't saved. Fix the fields marked and try again.",
    description: "Error summary after a refused save",
  },
  readOnly: {
    id: "people.profile.readOnly",
    defaultMessage: "You can see this record but not change it.",
    description: "Shown without hr.worker.edit",
  },
  identity: { id: "people.profile.identity", defaultMessage: "Identity", description: "Section" },
  contactSection: {
    id: "people.profile.contactSection",
    defaultMessage: "Contact and address",
    description: "Section",
  },
  employment: {
    id: "people.profile.employment",
    defaultMessage: "Employment",
    description: "Section",
  },
  legalFirst: {
    id: "people.profile.legalFirst",
    defaultMessage: "Legal first name",
    description: "Field",
  },
  legalLast: {
    id: "people.profile.legalLast",
    defaultMessage: "Legal last name",
    description: "Field",
  },
  preferred: {
    id: "people.profile.preferred",
    defaultMessage: "Preferred name",
    description: "Field",
  },
  dob: { id: "people.profile.dob", defaultMessage: "Date of birth", description: "Field" },
  language: {
    id: "people.profile.language",
    defaultMessage: "Language",
    description: "Field: stubs, slips and letters in this language",
  },
  languageName: {
    id: "people.profile.languageName",
    defaultMessage: "{code, select, fr_ca {French} other {English}}",
    description: "Language option",
  },
  email: { id: "people.profile.email", defaultMessage: "Email", description: "Field" },
  phone: { id: "people.profile.phone", defaultMessage: "Phone", description: "Field" },
  address1: { id: "people.profile.address1", defaultMessage: "Address", description: "Field" },
  address2: {
    id: "people.profile.address2",
    defaultMessage: "Address line 2",
    description: "Field",
  },
  city: { id: "people.profile.city", defaultMessage: "City", description: "Field" },
  province: { id: "people.profile.province", defaultMessage: "Province", description: "Field" },
  noProvince: {
    id: "people.profile.noProvince",
    defaultMessage: "Choose…",
    description: "Empty province option",
  },
  postalCode: {
    id: "people.profile.postalCode",
    defaultMessage: "Postal code",
    description: "Field (never ZIP)",
  },
  hireDate: { id: "people.profile.hireDate", defaultMessage: "Hire date", description: "Field" },
  terminationDate: {
    id: "people.profile.terminationDate",
    defaultMessage: "Termination date",
    description: "Field (read-only: set by Terminate)",
  },
  payMethod: { id: "people.profile.payMethod", defaultMessage: "Pay method", description: "Field" },
  linkedContact: {
    id: "people.profile.linkedContact",
    defaultMessage: "Linked contact",
    description: "Field: the contact used for T4A slips and reimbursements",
  },
  noContact: {
    id: "people.profile.noContact",
    defaultMessage: "None",
    description: "No linked contact",
  },
  sin: { id: "people.profile.sin", defaultMessage: "SIN", description: "Field" },
  provinceOfEmployment: {
    id: "people.profile.provinceOfEmployment",
    defaultMessage: "Province of employment",
    description: "Heading of the effective-dated province history",
  },
  provinceHint: {
    id: "people.profile.provinceHint",
    defaultMessage: "It selects the tax tables; Quebec adds QPP and QPIP.",
    description: "Hint under the province history",
  },
  historyFrom: { id: "people.profile.historyFrom", defaultMessage: "From", description: "Column" },
  historyTo: { id: "people.profile.historyTo", defaultMessage: "To", description: "Column" },
  historyProvince: {
    id: "people.profile.historyProvince",
    defaultMessage: "Province",
    description: "Column",
  },
  current: {
    id: "people.profile.current",
    defaultMessage: "current",
    description: "Marks the province row in force",
  },
  moveTitle: {
    id: "people.profile.moveTitle",
    defaultMessage: "Change province from a date",
    description: "Small form under the history",
  },
  moveProvince: {
    id: "people.profile.moveProvince",
    defaultMessage: "New province",
    description: "Field",
  },
  moveFrom: {
    id: "people.profile.moveFrom",
    defaultMessage: "Effective from",
    description: "Field",
  },
  moveApply: {
    id: "people.profile.moveApply",
    defaultMessage: "Record the move",
    description: "Button",
  },
  periods: {
    id: "people.profile.periods",
    defaultMessage: "Employment periods",
    description: "Heading",
  },
  period: {
    id: "people.profile.period",
    defaultMessage: "{start} – {end}",
    description: "One employment period",
  },
  present: { id: "people.profile.present", defaultMessage: "present", description: "Open period" },
  statusMenu: {
    id: "people.profile.statusMenu",
    defaultMessage: "Change status",
    description: "Group of status actions",
  },
  action: {
    id: "people.profile.action",
    defaultMessage:
      "{action, select, activate {Activate} start_leave {Start leave} end_leave {Back from leave} terminate {Terminate…} rehire {Rehire…} other {{action}}}",
    description: "Status action button",
  },
  actionDay: {
    id: "people.profile.actionDay",
    defaultMessage: "{action, select, terminate {Last day of work} other {Rehire date}}",
    description: "Date asked by Terminate / Rehire",
  },
  actionReason: {
    id: "people.profile.actionReason",
    defaultMessage: "Reason (optional)",
    description: "Termination reason",
  },
  confirm: { id: "people.profile.confirm", defaultMessage: "Confirm", description: "Button" },
  cancel: { id: "people.profile.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "people.profile.close", defaultMessage: "Close", description: "Dialog ×" },
  actionFailed: {
    id: "people.profile.actionFailed",
    defaultMessage: "The status wasn't changed: {reason}",
    description: "Status action refused",
  },
  stub: {
    id: "people.profile.stub",
    defaultMessage:
      "{tab, select, job {Pay rates and schedules arrive with pay runs (N-02).} tax {TD1 claim amounts arrive with earnings and deductions (N-03).} benefits {Benefits arrive with earnings, deductions and benefits (N-03).} leave {Leave balances and requests arrive with leave management (M-03).} documents {HR documents and letters arrive with M-05.} payHistory {Pay stubs appear here once pay runs are posted (N-05).} other {Nothing here yet.}}",
    description: "Empty state of a tab whose data comes in a later deliverable",
  },
  bankIntro: {
    id: "people.profile.bankIntro",
    defaultMessage:
      "Direct-deposit details are encrypted and masked. Without them the employee is paid by cheque.",
    description: "Bank tab intro",
  },
  bankAccount: {
    id: "people.profile.bankAccount",
    defaultMessage: "Bank account",
    description: "Masked bank account field",
  },
  bankInstitution: {
    id: "people.profile.bankInstitution",
    defaultMessage: "Institution (3 digits)",
    description: "Field",
  },
  bankTransit: {
    id: "people.profile.bankTransit",
    defaultMessage: "Transit (5 digits)",
    description: "Field",
  },
  bankAccountNumber: {
    id: "people.profile.bankAccountNumber",
    defaultMessage: "Account (7–12 digits)",
    description: "Field",
  },
  bankReplace: {
    id: "people.profile.bankReplace",
    defaultMessage: "Enter new bank details to replace the ones on file.",
    description: "Hint",
  },
  auditIntro: {
    id: "people.profile.auditIntro",
    defaultMessage:
      "Every change and every reveal of the SIN or bank details is logged — never the values.",
    description: "Audit tab intro",
  },
  leaveTitle: {
    id: "people.profile.leaveTitle",
    defaultMessage: "Leave without saving?",
    description: "Unsaved-changes dialog title",
  },
  leaveBody: {
    id: "people.profile.leaveBody",
    defaultMessage: "Your changes to this employee will be lost.",
    description: "Unsaved-changes dialog body",
  },
  stay: { id: "people.profile.stay", defaultMessage: "Stay", description: "Button" },
  leave: {
    id: "people.profile.leave",
    defaultMessage: "Discard changes",
    description: "Button: leave without saving",
  },
  unsaved: {
    id: "people.profile.unsaved",
    defaultMessage: "Unsaved changes",
    description: "Badge while the form has changes",
  },
});

/** MaskedField labels and the reveal / password confirmation flow (M-01-T13). */
export const mfm = defineMessages({
  sin: { id: "people.masked.sin", defaultMessage: "SIN", description: "Field name" },
  bank: {
    id: "people.masked.bank",
    defaultMessage: "Bank account",
    description: "Field name",
  },
  reveal: { id: "people.masked.reveal", defaultMessage: "Reveal", description: "Button" },
  revealing: {
    id: "people.masked.revealing",
    defaultMessage: "Checking…",
    description: "Reveal button while the value loads",
  },
  hide: {
    id: "people.masked.hide",
    defaultMessage: "Hide · {time}",
    description: "Re-mask button with the countdown (0:47)",
  },
  maskedDescription: {
    id: "people.masked.maskedDescription",
    defaultMessage: "{field}, masked, ends in {digits}",
    description: "What screen readers hear for a masked value",
  },
  revealedAnnouncement: {
    id: "people.masked.revealedAnnouncement",
    defaultMessage: "{field} shown for {seconds, number} seconds",
    description: "Live announcement after a reveal",
  },
  remasked: {
    id: "people.masked.remasked",
    defaultMessage: "{field} masked again",
    description: "Live announcement when the value is hidden again",
  },
  emptySin: {
    id: "people.masked.emptySin",
    defaultMessage: "No SIN on file",
    description: "Empty SIN",
  },
  emptyBank: {
    id: "people.masked.emptyBank",
    defaultMessage: "No bank details on file",
    description: "Empty bank details",
  },
  confirmTitle: {
    id: "people.masked.confirmTitle",
    defaultMessage: "Confirm it's you",
    description: "Password confirmation dialog title",
  },
  confirmBody: {
    id: "people.masked.confirmBody",
    defaultMessage:
      "Revealing a SIN or bank account needs your password. It stays confirmed for 5 minutes, and the reveal is logged.",
    description: "Password confirmation dialog body",
  },
  password: { id: "people.masked.password", defaultMessage: "Password", description: "Field" },
  confirm: { id: "people.masked.confirm", defaultMessage: "Confirm", description: "Button" },
  cancel: { id: "people.masked.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "people.masked.close", defaultMessage: "Close", description: "Dialog ×" },
  wrongPassword: {
    id: "people.masked.wrongPassword",
    defaultMessage: "That password isn't right. Try again.",
    description: "Password confirmation refused",
  },
  noPermission: {
    id: "people.masked.noPermission",
    defaultMessage: "You don't have permission to see the full value.",
    description: "Reveal refused (403)",
  },
  failed: {
    id: "people.masked.failed",
    defaultMessage: "The value couldn't be shown. Try again.",
    description: "Reveal failed",
  },
});

/** The add-employee wizard (M-01-T14). */
export const wzm = defineMessages({
  title: {
    id: "people.wizard.title",
    defaultMessage: "New employee",
    description: "Wizard heading",
  },
  steps: {
    id: "people.wizard.steps",
    defaultMessage: "Steps",
    description: "Accessible name of the stepper",
  },
  step: {
    id: "people.wizard.step",
    defaultMessage:
      "{step, select, essentials {Essentials} td1 {TD1 (placeholder)} bank {Bank (optional)} invite {Invite to self-service} other {{step}}}",
    description: "Step names",
  },
  progress: {
    id: "people.wizard.progress",
    defaultMessage: "Step {current, number} of {total, number}: {name}",
    description: "Announced when the step changes",
  },
  intro: {
    id: "people.wizard.intro",
    defaultMessage: "Only what is needed now — about 3 minutes. Everything else can wait.",
    description: "Essentials step intro",
  },
  type: { id: "people.wizard.type", defaultMessage: "Type", description: "Field" },
  sinHint: {
    id: "people.wizard.sinHint",
    defaultMessage: "Optional now. Formats as 123 456 789 and is checked as you type.",
    description: "Hint under the SIN field",
  },
  sinInvalid: {
    id: "people.wizard.sinInvalid",
    defaultMessage:
      "This SIN doesn't pass the CRA check-digit test. Please re-check the number on the employee's SIN letter.",
    description: "Inline SIN error",
  },
  sinValid: {
    id: "people.wizard.sinValid",
    defaultMessage: "Valid SIN: the check digit is right.",
    description: "Inline SIN confirmation",
  },
  sinExpiry: {
    id: "people.wizard.sinExpiry",
    defaultMessage: "SIN expiry date",
    description: "Field shown for a temporary SIN (starts with 9)",
  },
  sinExpiryHint: {
    id: "people.wizard.sinExpiryHint",
    defaultMessage: "A temporary SIN (starting with 9) needs its expiry date.",
    description: "Hint",
  },
  td1Body: {
    id: "people.wizard.td1Body",
    defaultMessage:
      "Until earnings and deductions arrive (N-03), the employee is set up with the basic personal amount (claim code 1). You can record the signed TD1 later.",
    description: "TD1 placeholder step",
  },
  bankBody: {
    id: "people.wizard.bankBody",
    defaultMessage:
      "Optional. Skip it and the employee is paid by cheque until bank details are entered — the employee can add them in self-service.",
    description: "Bank step intro",
  },
  inviteLabel: {
    id: "people.wizard.inviteLabel",
    defaultMessage: "Send {email} an invitation to self-service (Employee role)",
    description: "Checkbox",
  },
  inviteNoEmail: {
    id: "people.wizard.inviteNoEmail",
    defaultMessage: "Add an email address to invite the employee to self-service.",
    description: "Invite step without an email",
  },
  draftNote: {
    id: "people.wizard.draftNote",
    defaultMessage: "Saved as a draft. You can leave and resume from the employee list.",
    description: "Shown after the first step",
  },
  back: { id: "people.wizard.back", defaultMessage: "Back", description: "Button" },
  next: { id: "people.wizard.next", defaultMessage: "Next", description: "Button (Enter)" },
  skip: { id: "people.wizard.skip", defaultMessage: "Skip", description: "Button" },
  finish: {
    id: "people.wizard.finish",
    defaultMessage: "Add employee",
    description: "Last step: activates the employee",
  },
  cancel: { id: "people.wizard.cancel", defaultMessage: "Cancel", description: "Link" },
  failed: {
    id: "people.wizard.failed",
    defaultMessage: "Some details need attention.",
    description: "Error summary",
  },
  inviteFailed: {
    id: "people.wizard.inviteFailed",
    defaultMessage: "The employee was added, but the invitation couldn't be sent.",
    description: "Invitation failed",
  },
});

/** The worker import (M-01-T15). */
export const imm = defineMessages({
  title: { id: "people.import.title", defaultMessage: "Import workers", description: "Heading" },
  intro: {
    id: "people.import.intro",
    defaultMessage:
      "CSV or Excel. Rows match existing workers by External ID, then employee number — never by name. A blank cell keeps the current value; __CLEAR__ empties it. SINs are checked; bank details aren't imported.",
    description: "Intro",
  },
  file: { id: "people.import.file", defaultMessage: "File", description: "File input label" },
  check: {
    id: "people.import.check",
    defaultMessage: "Review the file (dry run)",
    description: "Runs the dry run: nothing is written",
  },
  mapping: {
    id: "people.import.mapping",
    defaultMessage: "Columns",
    description: "Heading of the mapping table",
  },
  column: { id: "people.import.column", defaultMessage: "Column in the file", description: "Th" },
  field: { id: "people.import.field", defaultMessage: "Numo9 field", description: "Th" },
  ignore: {
    id: "people.import.ignore",
    defaultMessage: "Don't import",
    description: "Mapping option",
  },
  recheck: {
    id: "people.import.recheck",
    defaultMessage: "Review again with this mapping",
    description: "Button",
  },
  counts: {
    id: "people.import.counts",
    defaultMessage:
      "{create, number} new · {update, number} updated · {unchanged, number} unchanged · {error, number} with errors",
    description: "Dry-run totals",
  },
  dryRunNote: {
    id: "people.import.dryRunNote",
    defaultMessage: "Nothing has been written yet.",
    description: "Under the dry-run totals",
  },
  appliedNote: {
    id: "people.import.appliedNote",
    defaultMessage: "Imported. Rows with errors were skipped.",
    description: "After applying",
  },
  apply: {
    id: "people.import.apply",
    defaultMessage: "Import {count, plural, one {# worker} other {# workers}}",
    description: "Applies the import",
  },
  row: { id: "people.import.row", defaultMessage: "Row", description: "Th" },
  worker: { id: "people.import.worker", defaultMessage: "Worker", description: "Th" },
  action: { id: "people.import.action", defaultMessage: "What happens", description: "Th" },
  details: { id: "people.import.details", defaultMessage: "Details", description: "Th" },
  actionName: {
    id: "people.import.actionName",
    defaultMessage:
      "{action, select, create {New} update {Update} unchanged {No change} error {Error} other {{action}}}",
    description: "Row action",
  },
  changed: {
    id: "people.import.changed",
    defaultMessage: "Changes: {fields}",
    description: "Changed fields of a row (SIN shown as masked)",
  },
  fieldError: {
    id: "people.import.fieldError",
    defaultMessage: "{field}: {message}",
    description: "A row error with its column",
  },
  failed: {
    id: "people.import.failed",
    defaultMessage: "The file couldn't be read: {reason}",
    description: "Upload refused",
  },
  back: {
    id: "people.import.back",
    defaultMessage: "Back to employees",
    description: "Link",
  },
});

/** The department tree editor (M-02-T09). */
export const dtm = defineMessages({
  title: {
    id: "people.departments.title",
    defaultMessage: "Departments & positions",
    description: "Heading",
  },
  tree: {
    id: "people.departments.tree",
    defaultMessage: "Departments",
    description: "Accessible name of the department tree",
  },
  add: { id: "people.departments.add", defaultMessage: "New department", description: "Button" },
  orgChart: {
    id: "people.departments.orgChart",
    defaultMessage: "Org chart",
    description: "Link to the org chart",
  },
  filter: {
    id: "people.departments.filter",
    defaultMessage: "Filter departments",
    description: "Search box",
  },
  showArchived: {
    id: "people.departments.showArchived",
    defaultMessage: "Show archived",
    description: "Checkbox",
  },
  counts: {
    id: "people.departments.counts",
    defaultMessage:
      "{people, plural, one {# person} other {# people}} · {positions, plural, one {# position} other {# positions}}",
    description: "Under a department in the tree",
  },
  archivedBadge: {
    id: "people.departments.archivedBadge",
    defaultMessage: "Archived",
    description: "Badge",
  },
  dragHandle: {
    id: "people.departments.dragHandle",
    defaultMessage: "Move {name}",
    description: "Drag handle (drag onto another department)",
  },
  moveTo: {
    id: "people.departments.moveTo",
    defaultMessage: "Move to…",
    description: "Keyboard alternative to drag and drop: choose the new parent",
  },
  moveToLabel: {
    id: "people.departments.moveToLabel",
    defaultMessage: "Move {name} to…",
    description: "Accessible name of a row's Move to… list",
  },
  topLevel: {
    id: "people.departments.topLevel",
    defaultMessage: "Top level",
    description: "Parent option: no parent",
  },
  dropHint: {
    id: "people.departments.dropHint",
    defaultMessage:
      "Drag a department onto another to move it under it, or use Move to… from the keyboard.",
    description: "Hint under the tree",
  },
  empty: {
    id: "people.departments.empty",
    defaultMessage: "No departments yet. Add the first one — Operations, Sales, Finance…",
    description: "Empty state",
  },
  failed: {
    id: "people.departments.failed",
    defaultMessage: "The departments couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "people.departments.retry", defaultMessage: "Try again", description: "Button" },
  code: { id: "people.departments.code", defaultMessage: "Code", description: "Field" },
  name: { id: "people.departments.name", defaultMessage: "Name", description: "Field" },
  parent: {
    id: "people.departments.parent",
    defaultMessage: "Parent department",
    description: "Field",
  },
  tracking: {
    id: "people.departments.tracking",
    defaultMessage: "Cost centre (tracking)",
    description: "Field: tracking option payroll journal lines carry",
  },
  trackingHint: {
    id: "people.departments.trackingHint",
    defaultMessage: "Payroll journal lines carry department = this value; the code when empty.",
    description: "Hint",
  },
  save: { id: "people.departments.save", defaultMessage: "Save", description: "Button" },
  create: {
    id: "people.departments.create",
    defaultMessage: "Add department",
    description: "Button of the new-department form",
  },
  cancel: { id: "people.departments.cancel", defaultMessage: "Cancel", description: "Button" },
  archive: {
    id: "people.departments.archive",
    defaultMessage: "Archive department",
    description: "Button",
  },
  restore: {
    id: "people.departments.restore",
    defaultMessage: "Restore",
    description: "Button for an archived department",
  },
  moved: {
    id: "people.departments.moved",
    defaultMessage: "{name} moved under {parent}.",
    description: "Toast after a move",
  },
  movedTop: {
    id: "people.departments.movedTop",
    defaultMessage: "{name} moved to the top level.",
    description: "Toast after a move to the top",
  },
  archived: {
    id: "people.departments.archived",
    defaultMessage: "{name} archived.",
    description: "Toast after archiving",
  },
  undo: { id: "people.departments.undo", defaultMessage: "Undo", description: "Toast action" },
  undoAlt: {
    id: "people.departments.undoAlt",
    defaultMessage: "Move it back with Move to…, or restore it from Show archived.",
    description: "How to undo without the toast",
  },
  region: {
    id: "people.departments.region",
    defaultMessage: "Notifications ({hotkey})",
    description: "Toast region",
  },
  close: { id: "people.departments.close", defaultMessage: "Close", description: "Toast ×" },
  refused: {
    id: "people.departments.refused",
    defaultMessage: "Not done: {reason}",
    description: "A refused move / save / archive",
  },
  positions: {
    id: "people.departments.positions",
    defaultMessage: "Positions",
    description: "Heading",
  },
  positionTitle: {
    id: "people.departments.positionTitle",
    defaultMessage: "Title",
    description: "Column / field",
  },
  fte: { id: "people.departments.fte", defaultMessage: "FTE", description: "Column / field" },
  payGrade: {
    id: "people.departments.payGrade",
    defaultMessage: "Pay grade",
    description: "Column",
  },
  gradeRange: {
    id: "people.departments.gradeRange",
    defaultMessage: "{min} – {max}",
    description: "Pay grade range",
  },
  gradeMin: {
    id: "people.departments.gradeMin",
    defaultMessage: "Pay grade minimum",
    description: "Field",
  },
  gradeMax: {
    id: "people.departments.gradeMax",
    defaultMessage: "Pay grade maximum",
    description: "Field",
  },
  people: { id: "people.departments.people", defaultMessage: "People", description: "Column" },
  addPosition: {
    id: "people.departments.addPosition",
    defaultMessage: "Add position",
    description: "Button",
  },
  noPositions: {
    id: "people.departments.noPositions",
    defaultMessage: "No positions in this department yet.",
    description: "Empty positions",
  },
  pick: {
    id: "people.departments.pick",
    defaultMessage: "Choose a department to see its details and positions.",
    description: "Detail panel without a selection",
  },
});

/** The org chart (M-02-T10) and its list view (M-02-T12). */
export const ocm = defineMessages({
  title: { id: "people.orgChart.title", defaultMessage: "Org chart", description: "Heading" },
  search: {
    id: "people.orgChart.search",
    defaultMessage: "Find a person or position",
    description: "Search box",
  },
  date: { id: "people.orgChart.date", defaultMessage: "As of", description: "Date field" },
  views: {
    id: "people.orgChart.views",
    defaultMessage: "View",
    description: "Accessible name of the Chart / List toggle",
  },
  chart: { id: "people.orgChart.chart", defaultMessage: "Chart", description: "Toggle" },
  list: { id: "people.orgChart.list", defaultMessage: "List", description: "Toggle" },
  zoomIn: { id: "people.orgChart.zoomIn", defaultMessage: "Zoom in", description: "Button (+)" },
  zoomOut: { id: "people.orgChart.zoomOut", defaultMessage: "Zoom out", description: "Button (−)" },
  fit: { id: "people.orgChart.fit", defaultMessage: "Fit", description: "Button: fit to screen" },
  canvas: {
    id: "people.orgChart.canvas",
    defaultMessage: "Org chart as of {date}: {count, plural, one {# person} other {# people}}",
    description: "Accessible name of the chart area",
  },
  card: {
    id: "people.orgChart.card",
    defaultMessage: "{name}, {title}",
    description: "Accessible name of a person's card",
  },
  noTitle: {
    id: "people.orgChart.noTitle",
    defaultMessage: "No position on this date",
    description: "Card subtitle for a manager without a position",
  },
  expand: {
    id: "people.orgChart.expand",
    defaultMessage: "Show {count, plural, one {# report} other {# reports}}",
    description: "Expands a collapsed node",
  },
  collapse: {
    id: "people.orgChart.collapse",
    defaultMessage: "Hide reports",
    description: "Collapses a node",
  },
  found: {
    id: "people.orgChart.found",
    defaultMessage: "{count, plural, =0 {No match} one {# match} other {# matches}}",
    description: "Live region after a search",
  },
  empty: {
    id: "people.orgChart.empty",
    defaultMessage:
      "Nobody has a position on this date yet. Assign positions and managers on each employee's Job & pay tab.",
    description: "Empty state",
  },
  failed: {
    id: "people.orgChart.failed",
    defaultMessage: "The org chart couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "people.orgChart.retry", defaultMessage: "Try again", description: "Button" },
  hint: {
    id: "people.orgChart.hint",
    defaultMessage:
      "Click a card to open the profile · drag to move around · wheel or + / − to zoom · dashed line = second manager",
    description: "Help under the chart",
  },
  listItem: {
    id: "people.orgChart.listItem",
    defaultMessage: "{name} — {title}",
    description: "A person in the list view",
  },
  departments: {
    id: "people.orgChart.departments",
    defaultMessage: "Departments & positions",
    description: "Link",
  },
});

/** The assignment panel on the profile's Job & pay tab (M-02-T11). */
export const apm = defineMessages({
  title: {
    id: "people.assignment.title",
    defaultMessage: "Position & reporting",
    description: "Heading",
  },
  current: {
    id: "people.assignment.current",
    defaultMessage: "Current (primary)",
    description: "Label",
  },
  none: {
    id: "people.assignment.none",
    defaultMessage: "No position yet. Choose one below — the org chart and payroll use it.",
    description: "No assignment",
  },
  summary: {
    id: "people.assignment.summary",
    defaultMessage: "{position} · {department}",
    description: "Position and department",
  },
  reportsTo: {
    id: "people.assignment.reportsTo",
    defaultMessage:
      "{manager, select, none {No manager} other {Reports to {manager}}} · since {since}",
    description: "Manager and start date",
  },
  secondary: {
    id: "people.assignment.secondary",
    defaultMessage: "Secondary: {position} · {department} — reports to {manager}",
    description: "A secondary (matrix) assignment",
  },
  change: {
    id: "people.assignment.change",
    defaultMessage: "Change position or manager",
    description: "Form heading",
  },
  position: { id: "people.assignment.position", defaultMessage: "Position", description: "Field" },
  choosePosition: {
    id: "people.assignment.choosePosition",
    defaultMessage: "Choose a position…",
    description: "Empty option",
  },
  manager: { id: "people.assignment.manager", defaultMessage: "Manager", description: "Field" },
  noManager: {
    id: "people.assignment.noManager",
    defaultMessage: "No manager",
    description: "Manager option",
  },
  from: {
    id: "people.assignment.from",
    defaultMessage: "Effective from",
    description: "Field",
  },
  primary: {
    id: "people.assignment.primary",
    defaultMessage: "Primary assignment (drives the org chart and payroll department)",
    description: "Checkbox",
  },
  save: { id: "people.assignment.save", defaultMessage: "Save assignment", description: "Button" },
  saved: {
    id: "people.assignment.saved",
    defaultMessage: "Assignment saved.",
    description: "Live region",
  },
  history: { id: "people.assignment.history", defaultMessage: "History", description: "Heading" },
  colFrom: { id: "people.assignment.colFrom", defaultMessage: "From", description: "Column" },
  colTo: { id: "people.assignment.colTo", defaultMessage: "To", description: "Column" },
  colPosition: {
    id: "people.assignment.colPosition",
    defaultMessage: "Position",
    description: "Column",
  },
  colManager: {
    id: "people.assignment.colManager",
    defaultMessage: "Manager",
    description: "Column",
  },
  colKind: { id: "people.assignment.colKind", defaultMessage: "Kind", description: "Column" },
  kind: {
    id: "people.assignment.kind",
    defaultMessage: "{primary, select, true {Primary} other {Secondary}}",
    description: "Primary or secondary assignment",
  },
  open: { id: "people.assignment.open", defaultMessage: "present", description: "No end date" },
  failed: {
    id: "people.assignment.failed",
    defaultMessage: "The assignments couldn't be loaded.",
    description: "Error",
  },
});
