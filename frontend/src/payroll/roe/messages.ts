import { defineMessages } from "@/i18n";

/** Records of Employment (N-09-T09): list, new-ROE form, ROE form with validation chips. */
export const roem = defineMessages({
  title: {
    id: "payroll.roe.title",
    defaultMessage: "Records of Employment",
    description: "Heading of the ROE list (Records of Employment, Service Canada)",
  },
  loading: {
    id: "payroll.roe.loading",
    defaultMessage: "Loading Records of Employment…",
    description: "Shown while ROE data loads",
  },
  unavailable: {
    id: "payroll.roe.unavailable",
    defaultMessage: "Records of Employment can't be shown right now. Try again in a moment.",
    description: "Error when ROE data can't be loaded",
  },
  intro: {
    id: "payroll.roe.intro",
    defaultMessage:
      "Prepare the ROE data when an employee's insurable earnings stop, export it for ROE Web and record the serial number Service Canada gives it. An ROE is due within 5 calendar days after the final pay period ends.",
    description: "Introduction under the ROE list heading",
  },
  empty: {
    id: "payroll.roe.empty",
    defaultMessage:
      "No Records of Employment yet. Start one when an employee leaves or has 7 days or more without pay.",
    description: "Empty state of the ROE list",
  },
  startTitle: {
    id: "payroll.roe.startTitle",
    defaultMessage: "Start an ROE",
    description: "Heading of the box that starts a new ROE",
  },
  worker: {
    id: "payroll.roe.worker",
    defaultMessage: "Employee",
    description: "Label of the employee picker / column",
  },
  chooseWorker: {
    id: "payroll.roe.chooseWorker",
    defaultMessage: "Choose an employee",
    description: "Placeholder option of the employee picker",
  },
  start: {
    id: "payroll.roe.start",
    defaultMessage: "Start ROE",
    description: "Link that opens the new-ROE form for the chosen employee",
  },
  colSelect: {
    id: "payroll.roe.colSelect",
    defaultMessage: "Select for export",
    description: "Screen-reader header of the row checkboxes",
  },
  colStatus: {
    id: "payroll.roe.colStatus",
    defaultMessage: "Status",
    description: "Column: ROE status",
  },
  colFinal: {
    id: "payroll.roe.colFinal",
    defaultMessage: "Final pay period ends",
    description: "Column: block 12 date",
  },
  colDue: {
    id: "payroll.roe.colDue",
    defaultMessage: "Due",
    description: "Column: due date",
  },
  colSerial: {
    id: "payroll.roe.colSerial",
    defaultMessage: "Serial number",
    description: "Column: ROE Web serial number",
  },
  colProblems: {
    id: "payroll.roe.colProblems",
    defaultMessage: "Validation",
    description: "Column: validation result",
  },
  select: {
    id: "payroll.roe.select",
    defaultMessage: "Select {name} for export",
    description: "Accessible label of a row checkbox",
  },
  exportSelected: {
    id: "payroll.roe.exportSelected",
    defaultMessage: "Export selected for ROE Web",
    description: "Link downloading the bulk ROE Web XML of the selected ROEs",
  },
  problems: {
    id: "payroll.roe.problems",
    defaultMessage: "{count, plural, one {# to fix} other {# to fix}}",
    description: "Number of validation errors of an ROE",
  },
  checks: {
    id: "payroll.roe.checks",
    defaultMessage: "{count, plural, one {# to review} other {# to review}}",
    description: "Number of validation warnings of an ROE",
  },
  allGood: {
    id: "payroll.roe.allGood",
    defaultMessage: "Complete",
    description: "An ROE without validation problems",
  },
  statusDraft: {
    id: "payroll.roe.statusDraft",
    defaultMessage: "Draft",
    description: "ROE status chip",
  },
  statusReady: {
    id: "payroll.roe.statusReady",
    defaultMessage: "Ready",
    description: "ROE status chip",
  },
  statusSubmitted: {
    id: "payroll.roe.statusSubmitted",
    defaultMessage: "Submitted",
    description: "ROE status chip",
  },
  statusAmended: {
    id: "payroll.roe.statusAmended",
    defaultMessage: "Amended",
    description: "ROE status chip",
  },
  chipOk: {
    id: "payroll.roe.chipOk",
    defaultMessage: "Complete",
    description: "Validation chip of a block or section that passes",
  },
  chipWarning: {
    id: "payroll.roe.chipWarning",
    defaultMessage: "Review",
    description: "Validation chip: something to review, not blocking",
  },
  chipError: {
    id: "payroll.roe.chipError",
    defaultMessage: "Fix",
    description: "Validation chip: must be fixed before continuing",
  },
  formTitle: {
    id: "payroll.roe.formTitle",
    defaultMessage: "Record of Employment — {name}",
    description: "Heading of the ROE form",
  },
  newTitle: {
    id: "payroll.roe.newTitle",
    defaultMessage: "New Record of Employment — {name}",
    description: "Heading of the new-ROE form",
  },
  dueLine: {
    id: "payroll.roe.dueLine",
    defaultMessage: "Due {date}",
    description: "Due date of the ROE (5 days after the final pay period)",
  },
  serialLine: {
    id: "payroll.roe.serialLine",
    defaultMessage: "Serial number {serial}",
    description: "Serial number of a submitted ROE",
  },
  amendsLine: {
    id: "payroll.roe.amendsLine",
    defaultMessage: "Amends ROE {serial}",
    description: "Block 2 line of an amended ROE",
  },
  amendmentOpen: {
    id: "payroll.roe.amendmentOpen",
    defaultMessage: "An amended ROE is being prepared.",
    description: "Link text to the open amendment",
  },
  summaryErrors: {
    id: "payroll.roe.summaryErrors",
    defaultMessage:
      "{count, plural, one {Fix before continuing: # problem} other {Fix before continuing: # problems}}",
    description: "Validation summary with errors",
  },
  summaryWarnings: {
    id: "payroll.roe.summaryWarnings",
    defaultMessage: "{count, plural, one {Review: # item} other {Review: # items}}",
    description: "Validation summary with warnings",
  },
  summaryValid: {
    id: "payroll.roe.summaryValid",
    defaultMessage: "Every block passes validation. You can mark it ready and export it.",
    description: "Validation summary when valid",
  },
  blockLine: {
    id: "payroll.roe.blockLine",
    defaultMessage: "Block {block}",
    description: "Prefix of a validation message naming its ROE block",
  },
  sectionIdentification: {
    id: "payroll.roe.sectionIdentification",
    defaultMessage: "Identification (blocks 1–3)",
    description: "ROE form section",
  },
  sectionEmployer: {
    id: "payroll.roe.sectionEmployer",
    defaultMessage: "Employer (blocks 4, 5, 7)",
    description: "ROE form section",
  },
  sectionEmployee: {
    id: "payroll.roe.sectionEmployee",
    defaultMessage: "Employee (blocks 8, 9, 13, 20)",
    description: "ROE form section",
  },
  sectionPeriod: {
    id: "payroll.roe.sectionPeriod",
    defaultMessage: "Pay period and dates (blocks 6, 10–12)",
    description: "ROE form section",
  },
  sectionInsurable: {
    id: "payroll.roe.sectionInsurable",
    defaultMessage: "Insurable hours and earnings (blocks 15A–15C)",
    description: "ROE form section",
  },
  sectionReason: {
    id: "payroll.roe.sectionReason",
    defaultMessage: "Reason, recall and comments (blocks 14, 16, 18)",
    description: "ROE form section",
  },
  sectionFinalPay: {
    id: "payroll.roe.sectionFinalPay",
    defaultMessage: "Final pay (blocks 17A–17C, 19)",
    description: "ROE form section",
  },
  fromOrganisation: {
    id: "payroll.roe.fromOrganisation",
    defaultMessage: "From the organisation settings — change them in Settings.",
    description: "Hint of the read-only employer blocks",
  },
  fromWorker: {
    id: "payroll.roe.fromWorker",
    defaultMessage: "From the employee's profile — change it there.",
    description: "Hint of the read-only employee blocks",
  },
  serial: {
    id: "payroll.roe.serial",
    defaultMessage: "Serial number (block 1)",
    description: "Field label",
  },
  notYet: {
    id: "payroll.roe.notYet",
    defaultMessage: "Given by ROE Web when submitted",
    description: "Shown when there is no serial number yet",
  },
  payrollReference: {
    id: "payroll.roe.payrollReference",
    defaultMessage: "Payroll reference (block 3)",
    description: "Field label",
  },
  employerName: {
    id: "payroll.roe.employerName",
    defaultMessage: "Name and address",
    description: "Label of the employer / employee identity",
  },
  rpAccount: {
    id: "payroll.roe.rpAccount",
    defaultMessage: "Payroll program account (block 5)",
    description: "Label of the RP account",
  },
  sin: {
    id: "payroll.roe.sin",
    defaultMessage: "Social insurance number (block 8)",
    description: "Label of the masked SIN",
  },
  occupation: {
    id: "payroll.roe.occupation",
    defaultMessage: "Occupation (block 13)",
    description: "Field label",
  },
  language: {
    id: "payroll.roe.language",
    defaultMessage: "Communication language (block 20)",
    description: "Field label",
  },
  payPeriodType: {
    id: "payroll.roe.payPeriodType",
    defaultMessage: "Pay period type (block 6)",
    description: "Field label",
  },
  firstDay: {
    id: "payroll.roe.firstDay",
    defaultMessage: "First day worked (block 10)",
    description: "Field label",
  },
  lastDay: {
    id: "payroll.roe.lastDay",
    defaultMessage: "Last day for which paid (block 11)",
    description: "Field label",
  },
  finalPeriod: {
    id: "payroll.roe.finalPeriod",
    defaultMessage: "Final pay period ending date (block 12)",
    description: "Field label",
  },
  hours: {
    id: "payroll.roe.hours",
    defaultMessage: "Total insurable hours (block 15A)",
    description: "Field label",
  },
  earnings: {
    id: "payroll.roe.earnings",
    defaultMessage: "Total insurable earnings (block 15B)",
    description: "Label of the computed 15B total",
  },
  earningsHint: {
    id: "payroll.roe.earningsHint",
    defaultMessage: "Worked out from the last {count} pay periods of block 15C when you save.",
    description: "Hint under 15B",
  },
  periodsTitle: {
    id: "payroll.roe.periodsTitle",
    defaultMessage: "Insurable earnings by pay period (block 15C)",
    description: "Heading of the 15C table",
  },
  periodsHint: {
    id: "payroll.roe.periodsHint",
    defaultMessage:
      "Pay period 1 is the final pay period. Report up to {count} pay periods; enter 0.00 for a period without earnings.",
    description: "Hint above the 15C table",
  },
  period: {
    id: "payroll.roe.period",
    defaultMessage: "Pay period",
    description: "Column: pay period number",
  },
  periodFinal: {
    id: "payroll.roe.periodFinal",
    defaultMessage: "{number} (final)",
    description: "Pay period 1 label",
  },
  amount: {
    id: "payroll.roe.amount",
    defaultMessage: "Amount",
    description: "Column / field: amount",
  },
  amountOf: {
    id: "payroll.roe.amountOf",
    defaultMessage: "Amount of pay period {number}",
    description: "Accessible label of a 15C amount input",
  },
  addPeriod: {
    id: "payroll.roe.addPeriod",
    defaultMessage: "Add pay period",
    description: "Adds a row to 15C",
  },
  removeLast: {
    id: "payroll.roe.removeLast",
    defaultMessage: "Remove last pay period",
    description: "Removes the last 15C row",
  },
  recall: {
    id: "payroll.roe.recall",
    defaultMessage: "Expected recall (block 14)",
    description: "Field label",
  },
  recallDate: {
    id: "payroll.roe.recallDate",
    defaultMessage: "Expected date of recall",
    description: "Field label",
  },
  reason: {
    id: "payroll.roe.reason",
    defaultMessage: "Reason for issuing (block 16)",
    description: "Field label",
  },
  chooseReason: {
    id: "payroll.roe.chooseReason",
    defaultMessage: "Choose a reason",
    description: "Placeholder option of the reason picker",
  },
  contactName: {
    id: "payroll.roe.contactName",
    defaultMessage: "Contact person (block 16)",
    description: "Field label",
  },
  contactPhone: {
    id: "payroll.roe.contactPhone",
    defaultMessage: "Contact telephone (block 16)",
    description: "Field label",
  },
  comments: {
    id: "payroll.roe.comments",
    defaultMessage: "Comments (block 18)",
    description: "Field label",
  },
  commentRequired: {
    id: "payroll.roe.commentRequired",
    defaultMessage: "This reason needs a comment.",
    description: "Hint when the reason needs block 18",
  },
  linesTitle: {
    id: "payroll.roe.linesTitle",
    defaultMessage: "Vacation pay, statutory holiday pay, other monies and special payments",
    description: "Heading of the block 17/19 lines",
  },
  noLines: {
    id: "payroll.roe.noLines",
    defaultMessage: "None",
    description: "No block 17 / 19 lines",
  },
  block: {
    id: "payroll.roe.block",
    defaultMessage: "Block",
    description: "Column / field: ROE block",
  },
  code: {
    id: "payroll.roe.code",
    defaultMessage: "Code",
    description: "Column / field: payment code",
  },
  startDate: {
    id: "payroll.roe.startDate",
    defaultMessage: "Date or start",
    description: "Column / field: holiday date or start date",
  },
  endDate: {
    id: "payroll.roe.endDate",
    defaultMessage: "End",
    description: "Column / field: end date",
  },
  per: {
    id: "payroll.roe.per",
    defaultMessage: "Per",
    description: "Column / field: per day or week (block 19)",
  },
  addLine: {
    id: "payroll.roe.addLine",
    defaultMessage: "Add line",
    description: "Adds a block 17 / 19 line",
  },
  removeLine: {
    id: "payroll.roe.removeLine",
    defaultMessage: "Remove line {number}",
    description: "Removes a block 17 / 19 line",
  },
  lineField: {
    id: "payroll.roe.lineField",
    defaultMessage: "{field}, line {number}",
    description: "Accessible label of a line input",
  },
  save: {
    id: "payroll.roe.save",
    defaultMessage: "Save",
    description: "Saves the ROE blocks",
  },
  saving: {
    id: "payroll.roe.saving",
    defaultMessage: "Saving…",
    description: "While saving",
  },
  saved: {
    id: "payroll.roe.saved",
    defaultMessage: "Saved. The validation below is up to date.",
    description: "After saving",
  },
  markReady: {
    id: "payroll.roe.markReady",
    defaultMessage: "Mark ready",
    description: "Action: draft → ready",
  },
  backToDraft: {
    id: "payroll.roe.backToDraft",
    defaultMessage: "Back to draft",
    description: "Action: ready → draft",
  },
  recordSubmission: {
    id: "payroll.roe.recordSubmission",
    defaultMessage: "Record submission…",
    description: "Opens the serial number dialog",
  },
  amend: {
    id: "payroll.roe.amend",
    defaultMessage: "Start amended ROE",
    description: "Action: create an amended ROE",
  },
  downloadSummary: {
    id: "payroll.roe.downloadSummary",
    defaultMessage: "Download summary (PDF)",
    description: "Link to the printable summary",
  },
  exportXml: {
    id: "payroll.roe.exportXml",
    defaultMessage: "Export for ROE Web (XML)",
    description: "Link to the ROE Web XML file",
  },
  exportBlocked: {
    id: "payroll.roe.exportBlocked",
    defaultMessage: "Fix the problems listed before exporting.",
    description: "Why the export is unavailable",
  },
  exportNoPermission: {
    id: "payroll.roe.exportNoPermission",
    defaultMessage: "You don't have permission to export ROE files (they hold the full SIN).",
    description: "Why the export is unavailable",
  },
  readOnly: {
    id: "payroll.roe.readOnly",
    defaultMessage:
      "This ROE can't be changed now. Move it back to draft, or start an amended ROE after it is submitted.",
    description: "Shown when the ROE is not editable",
  },
  submitTitle: {
    id: "payroll.roe.submitTitle",
    defaultMessage: "Record the ROE Web submission",
    description: "Heading of the serial number dialog",
  },
  submitHelp: {
    id: "payroll.roe.submitHelp",
    defaultMessage:
      "After you submit the ROE in ROE Web, enter the serial number Service Canada gave it (W or M followed by 8 digits).",
    description: "Help of the serial number dialog",
  },
  serialField: {
    id: "payroll.roe.serialField",
    defaultMessage: "Serial number",
    description: "Field of the dialog",
  },
  confirmSubmit: {
    id: "payroll.roe.confirmSubmit",
    defaultMessage: "Record submission",
    description: "Dialog confirm button",
  },
  cancel: {
    id: "payroll.roe.cancel",
    defaultMessage: "Cancel",
    description: "Closes a dialog",
  },
  readyDone: {
    id: "payroll.roe.readyDone",
    defaultMessage: "Marked ready. Export it for ROE Web, then record the serial number.",
    description: "After mark ready",
  },
  submittedDone: {
    id: "payroll.roe.submittedDone",
    defaultMessage: "Submission recorded with serial number {serial}.",
    description: "After recording the submission",
  },
  create: {
    id: "payroll.roe.create",
    defaultMessage: "Create ROE",
    description: "Creates the ROE from the new-ROE form",
  },
  creating: {
    id: "payroll.roe.creating",
    defaultMessage: "Creating…",
    description: "While creating",
  },
  created: {
    id: "payroll.roe.created",
    defaultMessage: "ROE created.",
    description: "After creating",
  },
  openRoe: {
    id: "payroll.roe.openRoe",
    defaultMessage: "Open the ROE",
    description: "Link to the created ROE",
  },
  prefilledFrom: {
    id: "payroll.roe.prefilledFrom",
    defaultMessage: "Prefilled from {source}",
    description: "Hint of a prefilled field",
  },
  sourceWorker: {
    id: "payroll.roe.sourceWorker",
    defaultMessage: "the employee's profile",
    description: "Prefill source",
  },
  sourcePosition: {
    id: "payroll.roe.sourcePosition",
    defaultMessage: "the employee's position",
    description: "Prefill source",
  },
  sourcePaySchedule: {
    id: "payroll.roe.sourcePaySchedule",
    defaultMessage: "the pay schedule",
    description: "Prefill source",
  },
  sourceOrganisation: {
    id: "payroll.roe.sourceOrganisation",
    defaultMessage: "the organisation settings",
    description: "Prefill source",
  },
  sourceUser: {
    id: "payroll.roe.sourceUser",
    defaultMessage: "your name",
    description: "Prefill source",
  },
  sourcePreviousRoe: {
    id: "payroll.roe.sourcePreviousRoe",
    defaultMessage: "the previous ROE",
    description: "Prefill source",
  },
  sourcePayroll: {
    id: "payroll.roe.sourcePayroll",
    defaultMessage: "payroll history",
    description: "Prefill source",
  },
  noPayrollHistory: {
    id: "payroll.roe.noPayrollHistory",
    defaultMessage:
      "Insurable hours and earnings by pay period aren't filled from pay runs yet: enter them on the ROE after you create it.",
    description: "Shown when payroll history can't prefill 15A–15C",
  },
  missingWorker: {
    id: "payroll.roe.missingWorker",
    defaultMessage: "Choose the employee from the Records of Employment list.",
    description: "Shown when the new form has no worker",
  },
  chooseType: {
    id: "payroll.roe.chooseType",
    defaultMessage: "Choose a pay period type",
    description: "Placeholder option",
  },
  back: {
    id: "payroll.roe.back",
    defaultMessage: "All Records of Employment",
    description: "Link back to the list",
  },
});
