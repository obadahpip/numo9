import { defineMessages } from "@/i18n";

/** Move to Numo9 — the Xero importer wizard (T-01-T25 …), wireframes 700–707. */
export const xm = defineMessages({
  title: {
    id: "xeroImport.title",
    defaultMessage: "Move your books from Xero",
    description: "Page heading",
  },
  intro: {
    id: "xeroImport.intro",
    defaultMessage:
      "Export your files from Xero, drop them here and check what Numo9 found. Nothing is written to your books until you import.",
    description: "Text under the heading",
  },
  guide: {
    id: "xeroImport.guide",
    defaultMessage: "Read the guide: how to export each file from Xero and what each step does",
    description: "Link to the Move from Xero to Numo9 guide",
  },
  steps: {
    id: "xeroImport.steps",
    defaultMessage: "Move to Numo9 steps",
    description: "Accessible name of the stepper",
  },
  progress: {
    id: "xeroImport.progress",
    defaultMessage: "{percent} % complete",
    description: "Stepper progress",
  },
  stepItem: {
    id: "xeroImport.stepItem",
    defaultMessage: "{n}. {name}{done, select, yes { (done)} other {}}",
    description: "A step of the stepper",
  },
  stepFiles: {
    id: "xeroImport.stepFiles",
    defaultMessage: "Conversion date and files",
    description: "Wizard step",
  },
  stepCheck: {
    id: "xeroImport.stepCheck",
    defaultMessage: "Verify files",
    description: "Wizard step",
  },
  stepReview: {
    id: "xeroImport.stepReview",
    defaultMessage: "Review mappings",
    description: "Wizard step",
  },
  stepDryRun: {
    id: "xeroImport.stepDryRun",
    defaultMessage: "Dry run report",
    description: "Wizard step",
  },
  stepImport: {
    id: "xeroImport.stepImport",
    defaultMessage: "Import and reconcile",
    description: "Wizard step",
  },
  stepFinalise: {
    id: "xeroImport.stepFinalise",
    defaultMessage: "Finalise and lock",
    description: "Wizard step",
  },
  revisit: {
    id: "xeroImport.revisit",
    defaultMessage: "Each step can be revisited.",
    description: "Stepper note",
  },
  loading: { id: "xeroImport.loading", defaultMessage: "Loading…", description: "Loading state" },
  loadFailed: {
    id: "xeroImport.loadFailed",
    defaultMessage: "The import couldn't be loaded",
    description: "Error state title",
  },
  loadFailedBody: {
    id: "xeroImport.loadFailedBody",
    defaultMessage: "Make sure you're online and try again.",
    description: "Error state body",
  },
  retry: { id: "xeroImport.retry", defaultMessage: "Try again", description: "Button" },
  source: {
    id: "xeroImport.source",
    defaultMessage: "Source: Xero (CSV or Excel exports)",
    description: "Source line",
  },
  dateLabel: {
    id: "xeroImport.dateLabel",
    defaultMessage: "Conversion date",
    description: "Field",
  },
  dateHelp: {
    id: "xeroImport.dateHelp",
    defaultMessage:
      "The first day your books are kept in Numo9 — usually the first day of your fiscal year. Opening balances are taken at the day before.",
    description: "Field help",
  },
  start: {
    id: "xeroImport.start",
    defaultMessage: "Start",
    description: "Button: start the import",
  },
  locked: {
    id: "xeroImport.locked",
    defaultMessage:
      "This organisation's move from Xero was finalised on {date}. Later imports go into unlocked periods only.",
    description: "Locked state",
  },
  checklist: {
    id: "xeroImport.checklist",
    defaultMessage: "Files to export from Xero — {done} of {total} added",
    description: "Checklist heading",
  },
  howTo: {
    id: "xeroImport.howTo",
    defaultMessage: "How to export",
    description: "Help toggle of a checklist row",
  },
  added: {
    id: "xeroImport.added",
    defaultMessage: "{name} (added)",
    description: "Checklist row, file present",
  },
  missing: {
    id: "xeroImport.missing",
    defaultMessage: "{name} (not added yet)",
    description: "Checklist row, no file",
  },
  drop: {
    id: "xeroImport.drop",
    defaultMessage: "Drop all your Xero files here",
    description: "Drop zone",
  },
  dropHelp: {
    id: "xeroImport.dropHelp",
    defaultMessage: "CSV or XLSX · any column order · Ctrl+U to choose files",
    description: "Drop zone help",
  },
  choose: { id: "xeroImport.choose", defaultMessage: "Choose files…", description: "Button" },
  chooseLabel: {
    id: "xeroImport.chooseLabel",
    defaultMessage: "Xero export files",
    description: "File input label",
  },
  check: {
    id: "xeroImport.check",
    defaultMessage: "Verify my files",
    description: "Primary button",
  },
  nothingWritten: {
    id: "xeroImport.nothingWritten",
    defaultMessage: "Nothing is written to your books until you import.",
    description: "Reassurance next to the primary button",
  },
  noFiles: {
    id: "xeroImport.noFiles",
    defaultMessage: "No files yet",
    description: "Empty state title",
  },
  noFilesBody: {
    id: "xeroImport.noFilesBody",
    defaultMessage: "Drop the files you exported from Xero, or choose them with Ctrl+U.",
    description: "Empty state body",
  },
  reading: {
    id: "xeroImport.reading",
    defaultMessage: "Reading {name}…",
    description: "File card while uploading",
  },
  refused: {
    id: "xeroImport.refused",
    defaultMessage: "{name} wasn't added",
    description: "Error card title",
  },
  unreadable: {
    id: "xeroImport.unreadable",
    defaultMessage: "{name} can't be read",
    description: "Error card title",
  },
  cardDetails: {
    id: "xeroImport.cardDetails",
    defaultMessage:
      "{encoding} · {rows, plural, one {# row} other {# rows}}{dates, select, none {} other { · {dates}}}",
    description: "File card details",
  },
  cardType: {
    id: "xeroImport.cardType",
    defaultMessage: "Export type",
    description: "Select label on a file card",
  },
  cardDates: {
    id: "xeroImport.cardDates",
    defaultMessage: "Date format",
    description: "Select label on a file card",
  },
  decidedBy: {
    id: "xeroImport.decidedBy",
    defaultMessage: "Decided by row {row}: {value}",
    description: "Why the date format was chosen",
  },
  ambiguous: {
    id: "xeroImport.ambiguous",
    defaultMessage: "Every date could be read both ways: read day first — check it.",
    description: "Ambiguous date format",
  },
  closest: {
    id: "xeroImport.closest",
    defaultMessage: "Unknown file — closest: {types}",
    description: "Unknown file card",
  },
  preview: {
    id: "xeroImport.preview",
    defaultMessage: "Preview of {name} (first {count} rows)",
    description: "Preview table caption",
  },
  titlesSkipped: {
    id: "xeroImport.titlesSkipped",
    defaultMessage: "Header on row {row} (report titles above it skipped)",
    description: "Preview note",
  },
  rowNumber: { id: "xeroImport.rowNumber", defaultMessage: "Row", description: "Preview column" },
  showPreview: {
    id: "xeroImport.showPreview",
    defaultMessage: "Preview {name}",
    description: "Button",
  },
  continue: {
    id: "xeroImport.continue",
    defaultMessage: "Continue to review",
    description: "Button",
  },
  back: { id: "xeroImport.back", defaultMessage: "Back", description: "Button" },
  dmy: {
    id: "xeroImport.dmy",
    defaultMessage: "Day first (31-12-2026)",
    description: "Date format option",
  },
  mdy: {
    id: "xeroImport.mdy",
    defaultMessage: "Month first (12-31-2026)",
    description: "Date format option",
  },
  ymd: {
    id: "xeroImport.ymd",
    defaultMessage: "Year first (2026-12-31)",
    description: "Date format option",
  },
  text: {
    id: "xeroImport.text",
    defaultMessage: "Written month (31 Dec 2026)",
    description: "Date format option",
  },
  typeChart: {
    id: "xeroImport.type.chartOfAccounts",
    defaultMessage: "Chart of accounts",
    description: "Export type",
  },
  typeContacts: {
    id: "xeroImport.type.contacts",
    defaultMessage: "Contacts",
    description: "Export type",
  },
  typeItems: { id: "xeroImport.type.items", defaultMessage: "Items", description: "Export type" },
  typeSales: {
    id: "xeroImport.type.salesInvoices",
    defaultMessage: "Sales invoices and credit notes",
    description: "Export type",
  },
  typeBills: {
    id: "xeroImport.type.bills",
    defaultMessage: "Bills and supplier credits",
    description: "Export type",
  },
  typeJournals: {
    id: "xeroImport.type.manualJournals",
    defaultMessage: "Manual journals",
    description: "Export type",
  },
  typeTransactions: {
    id: "xeroImport.type.accountTransactions",
    defaultMessage: "Account transactions (bank lines)",
    description: "Export type",
  },
  typeAssets: {
    id: "xeroImport.type.fixedAssets",
    defaultMessage: "Fixed asset register",
    description: "Export type",
  },
  typeTb: {
    id: "xeroImport.type.trialBalance",
    defaultMessage: "Trial balance at the conversion date",
    description: "Export type",
  },
  typeAr: {
    id: "xeroImport.type.agedReceivables",
    defaultMessage: "Aged receivables detail",
    description: "Export type",
  },
  typeAp: {
    id: "xeroImport.type.agedPayables",
    defaultMessage: "Aged payables detail",
    description: "Export type",
  },
  typeRates: {
    id: "xeroImport.type.taxRates",
    defaultMessage: "Tax rates list",
    description: "Export type",
  },
  typePayroll: {
    id: "xeroImport.type.payrollYtd",
    defaultMessage: "Payroll year-to-date by employee",
    description: "Export type (the client's payroll system, not Xero)",
  },
  typeUnknown: {
    id: "xeroImport.type.unknown",
    defaultMessage: "Unknown file",
    description: "Export type",
  },
  helpReport: {
    id: "xeroImport.help.report",
    defaultMessage:
      "In Xero, open the report, set the date to the day before your conversion date, then Export as Excel.",
    description: "How to export: reports",
  },
  helpList: {
    id: "xeroImport.help.list",
    defaultMessage: "In Xero, open the list, choose Export and save the CSV file as it is.",
    description: "How to export: lists",
  },
  helpRates: {
    id: "xeroImport.help.rates",
    defaultMessage:
      "Copy the tax rates page into a spreadsheet with its name, rate and component columns.",
    description: "How to export: tax rates",
  },
  helpPayroll: {
    id: "xeroImport.help.payroll",
    defaultMessage:
      "From the payroll system you used until now, export each employee's year-to-date totals (gross pay, CPP, EI, income tax…) as at the day before your conversion date.",
    description: "How to export: payroll year-to-date",
  },
  mapTitle: {
    id: "xeroImport.mapTitle",
    defaultMessage: "Map the columns of {name}",
    description: "Mapping heading",
  },
  mapCaption: {
    id: "xeroImport.mapCaption",
    defaultMessage: "File columns and the Numo9 fields they go to (↑ / ↓ move between fields)",
    description: "Mapping table caption",
  },
  mapColumn: {
    id: "xeroImport.mapColumn",
    defaultMessage: "File column",
    description: "Mapping column header",
  },
  mapSamples: {
    id: "xeroImport.mapSamples",
    defaultMessage: "Sample values",
    description: "Mapping column header",
  },
  mapField: {
    id: "xeroImport.mapField",
    defaultMessage: "Numo9 field",
    description: "Mapping column header",
  },
  mapSource: {
    id: "xeroImport.mapSource",
    defaultMessage: "Suggested by",
    description: "Mapping column header",
  },
  mapFieldFor: {
    id: "xeroImport.mapFieldFor",
    defaultMessage: "Numo9 field for {column}",
    description: "Field picker label",
  },
  dontImport: {
    id: "xeroImport.dontImport",
    defaultMessage: "Don't import",
    description: "Field option",
  },
  requiredField: {
    id: "xeroImport.requiredField",
    defaultMessage: "{label} (required)",
    description: "Field option",
  },
  fromProfile: {
    id: "xeroImport.fromProfile",
    defaultMessage: "Saved profile",
    description: "Suggestion source",
  },
  fromSaved: {
    id: "xeroImport.fromSaved",
    defaultMessage: "Saved mapping",
    description: "Suggestion source",
  },
  fromExact: {
    id: "xeroImport.fromExact",
    defaultMessage: "Same name",
    description: "Suggestion source",
  },
  fromSimilar: {
    id: "xeroImport.fromSimilar",
    defaultMessage: "Similar name",
    description: "Suggestion source",
  },
  fromNone: {
    id: "xeroImport.fromNone",
    defaultMessage: "Needs attention",
    description: "Suggestion source",
  },
  profileApplied: {
    id: "xeroImport.profileApplied",
    defaultMessage: "Saved profile applied: {name}",
    description: "Mapping status",
  },
  requiredMissing: {
    id: "xeroImport.requiredMissing",
    defaultMessage: "Still to map: {fields}",
    description: "Mapping status",
  },
  requiredDone: {
    id: "xeroImport.requiredDone",
    defaultMessage: "Every required field has a column.",
    description: "Mapping status",
  },
  saveAs: {
    id: "xeroImport.saveAs",
    defaultMessage: "Save as a profile for the practice (optional)",
    description: "Field",
  },
  confirmMapping: {
    id: "xeroImport.confirmMapping",
    defaultMessage: "Confirm mapping",
    description: "Button",
  },
  mapColumns: {
    id: "xeroImport.mapColumns",
    defaultMessage: "Map columns of {name}",
    description: "Button on a file card",
  },
  prepare: {
    id: "xeroImport.prepare",
    defaultMessage: "Prepare the review",
    description: "Button: run the mappers",
  },
  prepareIntro: {
    id: "xeroImport.prepareIntro",
    defaultMessage:
      "Numo9 reads your files and proposes every mapping with its reason: account types and numbers, GIFI, tax codes, contacts, items and fixed assets.",
    description: "Review step intro",
  },
  reviewTabs: {
    id: "xeroImport.reviewTabs",
    defaultMessage: "What to review",
    description: "Tab list name",
  },
  tabAccounts: {
    id: "xeroImport.tabAccounts",
    defaultMessage: "Accounts",
    description: "Review tab",
  },
  acceptGifi: {
    id: "xeroImport.acceptGifi",
    defaultMessage: "Accept all GIFI suggestions",
    description: "Bulk button",
  },
  acceptSafe: {
    id: "xeroImport.acceptSafe",
    defaultMessage: "Accept all safe account mappings",
    description: "Bulk button",
  },
  oneByOne: {
    id: "xeroImport.oneByOne",
    defaultMessage: "Retypes, renumbers and the 820 split are confirmed one by one.",
    description: "Bulk bar note",
  },
  search: {
    id: "xeroImport.search",
    defaultMessage: "Search accounts",
    description: "Search field",
  },
  keyboard: {
    id: "xeroImport.keyboard",
    defaultMessage:
      "Keyboard: ↑ / ↓ row · Enter accept · E change · S skip · / search · Shift+A accept the GIFI group",
    description: "Keyboard help",
  },
  accountsCaption: {
    id: "xeroImport.accountsCaption",
    defaultMessage: "Xero accounts and Numo9's suggestions",
    description: "Table caption",
  },
  colAccount: {
    id: "xeroImport.colAccount",
    defaultMessage: "Xero account",
    description: "Column",
  },
  colSuggestions: {
    id: "xeroImport.colSuggestions",
    defaultMessage: "Suggestions",
    description: "Column",
  },
  colDecision: { id: "xeroImport.colDecision", defaultMessage: "Decision", description: "Column" },
  accountRow: {
    id: "xeroImport.accountRow",
    defaultMessage: "Account {code} {name}",
    description: "Row name",
  },
  split820: {
    id: "xeroImport.split820",
    defaultMessage: "820 Sales Tax split",
    description: "Row name of the split",
  },
  chipRetype: {
    id: "xeroImport.chipRetype",
    defaultMessage: "Retype → {to}",
    description: "Suggestion chip",
  },
  chipRenumber: {
    id: "xeroImport.chipRenumber",
    defaultMessage: "Renumber → {to}",
    description: "Suggestion chip",
  },
  chipPair: {
    id: "xeroImport.chipPair",
    defaultMessage: "Kept next to {to}",
    description: "Suggestion chip",
  },
  chipSplit: {
    id: "xeroImport.chipSplit",
    defaultMessage: "Split into 5 tax accounts",
    description: "Suggestion chip",
  },
  chipGifi: {
    id: "xeroImport.chipGifi",
    defaultMessage: "GIFI {code} · {confidence} %",
    description: "Suggestion chip",
  },
  accept: { id: "xeroImport.accept", defaultMessage: "Accept", description: "Button" },
  change: { id: "xeroImport.change", defaultMessage: "Change", description: "Button" },
  skip: { id: "xeroImport.skip", defaultMessage: "Skip", description: "Button" },
  save: { id: "xeroImport.save", defaultMessage: "Save", description: "Button" },
  editCode: { id: "xeroImport.editCode", defaultMessage: "Code", description: "Field" },
  editSubtype: { id: "xeroImport.editSubtype", defaultMessage: "Sub-type", description: "Field" },
  statePending: {
    id: "xeroImport.statePending",
    defaultMessage: "To review",
    description: "Decision state",
  },
  stateAccepted: {
    id: "xeroImport.stateAccepted",
    defaultMessage: "Accepted",
    description: "Decision state",
  },
  stateChanged: {
    id: "xeroImport.stateChanged",
    defaultMessage: "Changed",
    description: "Decision state",
  },
  stateSkipped: {
    id: "xeroImport.stateSkipped",
    defaultMessage: "Skipped",
    description: "Decision state",
  },
  bulkDone: {
    id: "xeroImport.bulkDone",
    defaultMessage: "{done, plural, one {# decision saved} other {# decisions saved}}.",
    description: "Bulk result",
  },
  bulkLeft: {
    id: "xeroImport.bulkLeft",
    defaultMessage:
      "{done, plural, one {# decision saved} other {# decisions saved}}; {left, plural, one {# needs} other {# need}} your review one by one.",
    description: "Bulk result",
  },
  tabTax: { id: "xeroImport.tabTax", defaultMessage: "Tax codes", description: "Review tab" },
  tabContacts: {
    id: "xeroImport.tabContacts",
    defaultMessage: "Contacts",
    description: "Review tab",
  },
  tabItems: { id: "xeroImport.tabItems", defaultMessage: "Items", description: "Review tab" },
  tabAssets: {
    id: "xeroImport.tabAssets",
    defaultMessage: "Fixed assets",
    description: "Review tab",
  },
  versionPill: {
    id: "xeroImport.versionPill",
    defaultMessage: "{code} · {from} → {to}",
    description: "Effective-dated code",
  },
  zeroOrExempt: {
    id: "xeroImport.zeroOrExempt",
    defaultMessage: "Zero-rated or exempt?",
    description: "Question",
  },
  exempt: {
    id: "xeroImport.exempt",
    defaultMessage: "Exempt (no input tax credits)",
    description: "Choice",
  },
  zeroRated: {
    id: "xeroImport.zeroRated",
    defaultMessage: "Zero-rated (input tax credits allowed)",
    description: "Choice",
  },
  duplicateTitle: {
    id: "xeroImport.duplicateTitle",
    defaultMessage: "Possible duplicate contacts",
    description: "Card title",
  },
  merge: { id: "xeroImport.merge", defaultMessage: "Merge", description: "Button" },
  keepBoth: { id: "xeroImport.keepBoth", defaultMessage: "Keep both", description: "Button" },
  contactLine: {
    id: "xeroImport.contactLine",
    defaultMessage:
      "{action, select, create {New contact} update {Updates the existing contact} other {No change}} · province {province} · {currency}",
    description: "What the import does with a contact",
  },
  roles: { id: "xeroImport.roles", defaultMessage: "Role", description: "Role picker legend" },
  customer: { id: "xeroImport.customer", defaultMessage: "Customer", description: "Role" },
  supplier: { id: "xeroImport.supplier", defaultMessage: "Supplier", description: "Role" },
  itemTracked: {
    id: "xeroImport.itemTracked",
    defaultMessage: "{code} {name} · tracked on {account} · {quantity} on hand worth {value}",
    description: "Item row",
  },
  itemService: {
    id: "xeroImport.itemService",
    defaultMessage: "{code} {name} · not tracked (never affects stock)",
    description: "Item row",
  },
  assetLine: {
    id: "xeroImport.assetLine",
    defaultMessage: "{number} {name} · cost {cost} · in service {date}",
    description: "Asset row",
  },
  ccaClass: { id: "xeroImport.ccaClass", defaultMessage: "CCA class", description: "Picker label" },
  noClass: {
    id: "xeroImport.noClass",
    defaultMessage: "None (not depreciable)",
    description: "Option",
  },
  classOption: {
    id: "xeroImport.classOption",
    defaultMessage: "Class {class}",
    description: "Option",
  },
  runDryRun: {
    id: "xeroImport.runDryRun",
    defaultMessage: "Run the dry run",
    description: "Button",
  },
  runAgain: {
    id: "xeroImport.runAgain",
    defaultMessage: "Run the dry run again",
    description: "Button",
  },
  summary: {
    id: "xeroImport.summary",
    defaultMessage: "Dry run summary",
    description: "Tiles list name",
  },
  tile: { id: "xeroImport.tile", defaultMessage: "{label}: {value}", description: "Summary tile" },
  wouldCreate: {
    id: "xeroImport.wouldCreate",
    defaultMessage: "Would create",
    description: "Action",
  },
  wouldUpdate: {
    id: "xeroImport.wouldUpdate",
    defaultMessage: "Would update",
    description: "Action",
  },
  skipped: { id: "xeroImport.skipped", defaultMessage: "Skipped", description: "Action" },
  rejected: { id: "xeroImport.rejected", defaultMessage: "Rejected", description: "Action" },
  tbDifference: {
    id: "xeroImport.tbDifference",
    defaultMessage: "Trial balance difference",
    description: "Tile",
  },
  filters: {
    id: "xeroImport.filters",
    defaultMessage: "Filter the rows",
    description: "Filter group",
  },
  all: { id: "xeroImport.all", defaultMessage: "All", description: "Filter" },
  rowsRegion: {
    id: "xeroImport.rowsRegion",
    defaultMessage: "Dry run rows ({count})",
    description: "Region name",
  },
  colFile: { id: "xeroImport.colFile", defaultMessage: "File · row", description: "Column" },
  colType: { id: "xeroImport.colType", defaultMessage: "Type", description: "Column" },
  colRecord: { id: "xeroImport.colRecord", defaultMessage: "Record", description: "Column" },
  colAction: { id: "xeroImport.colAction", defaultMessage: "Action", description: "Column" },
  colReason: { id: "xeroImport.colReason", defaultMessage: "Reason", description: "Column" },
  fileRow: {
    id: "xeroImport.fileRow",
    defaultMessage: "{file} · {row}",
    description: "Source of a row",
  },
  exportAs: {
    id: "xeroImport.exportAs",
    defaultMessage: "Export {format}",
    description: "Export link",
  },
  importButton: { id: "xeroImport.importButton", defaultMessage: "Import", description: "Button" },
  importBlocked: {
    id: "xeroImport.importBlocked",
    defaultMessage:
      "Import is blocked: {count, plural, one {# row is} other {# rows are}} rejected. Fix or skip them, then run the dry run again.",
    description: "Why Import is disabled",
  },
});
