import { defineMessages } from "@/i18n";

/** Recurring bills (E-03-T08): the template editor, its preview, the list and history — the
 * recurring invoice screens' wording, supplier side. */
export const rbm = defineMessages({
  newTitle: {
    id: "purchases.recurring.newTitle",
    defaultMessage: "New recurring bill",
    description: "Heading of the template editor for a new template",
  },
  title: {
    id: "purchases.recurring.title",
    defaultMessage: "Recurring bill {name}",
    description: "Heading of a saved template",
  },
  form: {
    id: "purchases.recurring.form",
    defaultMessage: "Recurring bill details",
    description: "Name of the header fields group",
  },
  name: { id: "purchases.recurring.name", defaultMessage: "Name", description: "Field" },
  nameHint: {
    id: "purchases.recurring.nameHint",
    defaultMessage: "For you only, e.g. Office rent — 120 King St.",
    description: "Hint under the template name",
  },
  supplier: {
    id: "purchases.recurring.supplier",
    defaultMessage: "Supplier",
    description: "Field",
  },
  chooseSupplier: {
    id: "purchases.recurring.chooseSupplier",
    defaultMessage: "Choose a supplier",
    description: "Supplier placeholder",
  },
  invoiceNo: {
    id: "purchases.recurring.invoiceNo",
    defaultMessage: "Supplier invoice number",
    description: "Field: the pattern of each bill's supplier invoice number",
  },
  invoiceNoHint: {
    id: "purchases.recurring.invoiceNoHint",
    defaultMessage:
      "Use placeholders to keep each bill's number unique, e.g. RENT-{example}. A number already used gets -2, -3…",
    description: "Hint under the supplier invoice number pattern",
  },
  reference: {
    id: "purchases.recurring.reference",
    defaultMessage: "Reference",
    description: "Field",
  },
  taxMode: {
    id: "purchases.recurring.taxMode",
    defaultMessage: "Amounts are",
    description: "Tax mode field",
  },
  taxExclusive: {
    id: "purchases.recurring.taxExclusive",
    defaultMessage: "Tax exclusive",
    description: "Tax mode option",
  },
  taxInclusive: {
    id: "purchases.recurring.taxInclusive",
    defaultMessage: "Tax inclusive",
    description: "Tax mode option",
  },
  taxNone: { id: "purchases.recurring.taxNone", defaultMessage: "No tax", description: "Option" },
  notes: { id: "purchases.recurring.notes", defaultMessage: "Notes", description: "Field" },
  placeholders: {
    id: "purchases.recurring.placeholders",
    defaultMessage:
      "Placeholders in the supplier invoice number, reference, notes and line descriptions are filled in on each bill:",
    description: "Hint listing the placeholders the generator resolves",
  },
  unknownPlaceholders: {
    id: "purchases.recurring.unknownPlaceholders",
    defaultMessage: "Not a placeholder, left as typed: {names}",
    description: "Warning: a typo in a placeholder name",
  },
  schedule: {
    id: "purchases.recurring.schedule",
    defaultMessage: "Schedule",
    description: "Schedule panel heading",
  },
  repeatEvery: {
    id: "purchases.recurring.repeatEvery",
    defaultMessage: "Repeat every",
    description: "Schedule interval field",
  },
  unit: { id: "purchases.recurring.unit", defaultMessage: "Period", description: "Schedule unit" },
  unitName: {
    id: "purchases.recurring.unitName",
    defaultMessage:
      "{frequency, select, weekly {week(s)} monthly {month(s)} quarterly {quarter(s)} other {year(s)}}",
    description: "Schedule unit option",
  },
  every: {
    id: "purchases.recurring.every",
    defaultMessage:
      "{frequency, select, weekly {Every {n, plural, one {week} other {# weeks}}} monthly {Every {n, plural, one {month} other {# months}}} quarterly {Every {n, plural, one {quarter} other {# quarters}}} other {Every {n, plural, one {year} other {# years}}}}",
    description: "A template's schedule in the list",
  },
  start: {
    id: "purchases.recurring.start",
    defaultMessage: "First bill on",
    description: "Schedule start date field",
  },
  end: {
    id: "purchases.recurring.end",
    defaultMessage: "Last bill by (optional)",
    description: "Schedule end date field",
  },
  nextDates: {
    id: "purchases.recurring.nextDates",
    defaultMessage: "Next {count} bill dates",
    description: "Heading of the schedule's next dates",
  },
  noDates: {
    id: "purchases.recurring.noDates",
    defaultMessage: "No more dates: the schedule has ended.",
    description: "Schedule has no future dates",
  },
  dueRule: {
    id: "purchases.recurring.dueRule",
    defaultMessage: "Each bill is due by the supplier's payment terms.",
    description: "Due-date rule hint",
  },
  mode: {
    id: "purchases.recurring.mode",
    defaultMessage: "On each date",
    description: "Mode radio group legend",
  },
  modeName: {
    id: "purchases.recurring.modeName",
    defaultMessage: "{mode, select, draft {Save as a draft} other {Approve}}",
    description: "Mode option and list cell",
  },
  modeHint: {
    id: "purchases.recurring.modeHint",
    defaultMessage:
      "{mode, select, draft {The bill waits in Drafts for you to check and approve.} other {The bill is approved and posted. When an approval rule or your limit asks, it waits for approval instead.}}",
    description: "What each mode does",
  },
  save: { id: "purchases.recurring.save", defaultMessage: "Save", description: "Button" },
  saving: { id: "purchases.recurring.saving", defaultMessage: "Saving…", description: "Busy" },
  saved: {
    id: "purchases.recurring.saved",
    defaultMessage: "Recurring bill saved. Changes apply to the next bills only.",
    description: "Notice after saving",
  },
  saveFailed: {
    id: "purchases.recurring.saveFailed",
    defaultMessage: "The recurring bill wasn't saved.",
    description: "Generic save error",
  },
  pause: { id: "purchases.recurring.pause", defaultMessage: "Pause", description: "Button" },
  resume: { id: "purchases.recurring.resume", defaultMessage: "Resume", description: "Button" },
  pausedNotice: {
    id: "purchases.recurring.pausedNotice",
    defaultMessage: "Paused: its dates are skipped until you resume it.",
    description: "Notice on a paused template",
  },
  status: {
    id: "purchases.recurring.status",
    defaultMessage: "{status, select, active {Active} paused {Paused} other {Ended}}",
    description: "Template status badge",
  },
  loadFailed: {
    id: "purchases.recurring.loadFailed",
    defaultMessage: "The recurring bill couldn't be loaded.",
    description: "Load error",
  },
  retry: { id: "purchases.recurring.retry", defaultMessage: "Try again", description: "Button" },
  previewTitle: {
    id: "purchases.recurring.previewTitle",
    defaultMessage: "Preview next bill",
    description: "Heading of the preview panel",
  },
  previewDate: {
    id: "purchases.recurring.previewDate",
    defaultMessage: "For",
    description: "Label of the occurrence date picker in the preview",
  },
  previewFailed: {
    id: "purchases.recurring.previewFailed",
    defaultMessage: "The next bill couldn't be previewed.",
    description: "Preview error",
  },
  previewNone: {
    id: "purchases.recurring.previewNone",
    defaultMessage: "The schedule has ended: there's no next bill.",
    description: "Preview of an ended template",
  },
  previewSkipped: {
    id: "purchases.recurring.previewSkipped",
    defaultMessage: "This date will be skipped: {reason}",
    description: "Preview warning: the occurrence would be skipped",
  },
  previewBillDate: {
    id: "purchases.recurring.previewBillDate",
    defaultMessage: "Bill date",
    description: "Preview field",
  },
  previewDue: {
    id: "purchases.recurring.previewDue",
    defaultMessage: "Due date",
    description: "Preview field",
  },
  previewPeriod: {
    id: "purchases.recurring.previewPeriod",
    defaultMessage: "Period",
    description: "Preview field",
  },
  previewPeriodValue: {
    id: "purchases.recurring.previewPeriodValue",
    defaultMessage: "{start} to {end}",
    description: "The period a bill covers",
  },
  previewLines: {
    id: "purchases.recurring.previewLines",
    defaultMessage: "Lines of the next bill",
    description: "Table caption",
  },
  previewDescription: {
    id: "purchases.recurring.previewDescription",
    defaultMessage: "Description",
    description: "Column",
  },
  previewAmount: {
    id: "purchases.recurring.previewAmount",
    defaultMessage: "Amount",
    description: "Column",
  },
  previewTax: { id: "purchases.recurring.previewTax", defaultMessage: "Tax", description: "Row" },
  previewTotal: {
    id: "purchases.recurring.previewTotal",
    defaultMessage: "Total",
    description: "Preview total row",
  },
  listTitle: {
    id: "purchases.recurring.listTitle",
    defaultMessage: "Recurring bills",
    description: "Heading of the list",
  },
  add: {
    id: "purchases.recurring.add",
    defaultMessage: "New recurring bill",
    description: "Link to a new template",
  },
  tabs: {
    id: "purchases.recurring.tabs",
    defaultMessage: "Recurring bills by status",
    description: "Name of the status tabs",
  },
  tab: {
    id: "purchases.recurring.tab",
    defaultMessage:
      "{status, select, all {All} active {Active} paused {Paused} other {Ended}} ({count})",
    description: "A status tab with its count",
  },
  search: {
    id: "purchases.recurring.search",
    defaultMessage: "Search by name, reference or supplier",
    description: "Search box",
  },
  listFailed: {
    id: "purchases.recurring.listFailed",
    defaultMessage: "Recurring bills couldn't load.",
    description: "List error",
  },
  emptyTitle: {
    id: "purchases.recurring.emptyTitle",
    defaultMessage: "No recurring bills here",
    description: "Empty list title",
  },
  emptyBody: {
    id: "purchases.recurring.emptyBody",
    defaultMessage:
      "Rent, leases, subscriptions: set the bill up once and Numo9 enters it on schedule.",
    description: "Empty list body",
  },
  nextRun: { id: "purchases.recurring.nextRun", defaultMessage: "Next run", description: "Column" },
  lastRun: { id: "purchases.recurring.lastRun", defaultMessage: "Last run", description: "Column" },
  statusColumn: {
    id: "purchases.recurring.statusColumn",
    defaultMessage: "Status",
    description: "Column",
  },
  generatedColumn: {
    id: "purchases.recurring.generatedColumn",
    defaultMessage: "History",
    description: "Column: bills generated and dates skipped",
  },
  generatedCount: {
    id: "purchases.recurring.generatedCount",
    defaultMessage:
      "{created, plural, one {# bill} other {# bills}}{skipped, plural, =0 {} one {, # skipped} other {, # skipped}}",
    description: "Bills generated and dates skipped",
  },
  templateTab: {
    id: "purchases.recurring.templateTab",
    defaultMessage: "Template",
    description: "Tab of the template editor",
  },
  historyTab: {
    id: "purchases.recurring.historyTab",
    defaultMessage: "Generated bills",
    description: "Tab of the history",
  },
  historyTitle: {
    id: "purchases.recurring.historyTitle",
    defaultMessage: "Generated bills and skipped dates",
    description: "History heading",
  },
  historyFailed: {
    id: "purchases.recurring.historyFailed",
    defaultMessage: "The history couldn't load.",
    description: "History error",
  },
  historyEmpty: {
    id: "purchases.recurring.historyEmpty",
    defaultMessage: "Nothing generated yet: the first bill comes on the next run.",
    description: "Empty history",
  },
  historyDate: {
    id: "purchases.recurring.historyDate",
    defaultMessage: "Date",
    description: "Column",
  },
  historyOutcome: {
    id: "purchases.recurring.historyOutcome",
    defaultMessage: "Outcome",
    description: "Column",
  },
  historyBill: {
    id: "purchases.recurring.historyBill",
    defaultMessage: "Bill",
    description: "Column",
  },
  historyDraft: {
    id: "purchases.recurring.historyDraft",
    defaultMessage: "Draft",
    description: "Link text of a generated draft (no number yet)",
  },
  runStatus: {
    id: "purchases.recurring.runStatus",
    defaultMessage: "{status, select, created {Created} other {Skipped}}",
    description: "A run's outcome",
  },
  previous: {
    id: "purchases.recurring.previous",
    defaultMessage: "Previous",
    description: "Button",
  },
  next: { id: "purchases.recurring.next", defaultMessage: "Next", description: "Button" },
});
