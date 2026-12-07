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
});
