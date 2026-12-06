import { defineMessages } from "@/i18n";

/** The year-end hub screen (N-08-T21). */
export const hubm = defineMessages({
  title: {
    id: "yearend.hub.title",
    defaultMessage: "Year-end · {year}",
    description: "Page heading with the tax year",
  },
  intro: {
    id: "yearend.hub.intro",
    defaultMessage:
      "Prepare the T4, T4A and T5 slips of the year, check them, then generate the CRA XML returns and the copies for employees and recipients. Numo9 prepares the files; you upload them to the CRA.",
    description: "Explanation under the heading",
  },
  taxYear: { id: "yearend.hub.taxYear", defaultMessage: "Tax year", description: "Year select" },
  status_open: {
    id: "yearend.hub.status.open",
    defaultMessage: "Open",
    description: "Year status",
  },
  status_reviewed: {
    id: "yearend.hub.status.reviewed",
    defaultMessage: "Reviewed",
    description: "Year status",
  },
  status_generated: {
    id: "yearend.hub.status.generated",
    defaultMessage: "Generated",
    description: "Year status",
  },
  status_amended: {
    id: "yearend.hub.status.amended",
    defaultMessage: "Amended",
    description: "Year status",
  },
  due: {
    id: "yearend.hub.due",
    defaultMessage: "Slips and Summaries due {date}",
    description: "Due date line",
  },
  dueRule: {
    id: "yearend.hub.dueRule",
    defaultMessage: "The last day of February, moved to the next business day after a weekend.",
    description: "How the due date is set",
  },
  efile: {
    id: "yearend.hub.efile",
    defaultMessage:
      "More than 5 {types} slips: the CRA requires you to file them over the Internet. Numo9 prepares and validates the XML; you upload it with Internet File Transfer — Numo9 never files.",
    description: "E-file notice (N-08-T22)",
  },
  steps: { id: "yearend.hub.steps", defaultMessage: "Steps", description: "Stepper label" },
  stepReview: {
    id: "yearend.hub.stepReview",
    defaultMessage: "1 Review the slips",
    description: "Stepper step",
  },
  stepGenerate: {
    id: "yearend.hub.stepGenerate",
    defaultMessage: "2 Generate and validate the XML",
    description: "Stepper step",
  },
  stepIssue: {
    id: "yearend.hub.stepIssue",
    defaultMessage: "3 Issue to employees",
    description: "Stepper step",
  },
  stepDone: { id: "yearend.hub.stepDone", defaultMessage: "done", description: "Step state" },
  stepCurrent: {
    id: "yearend.hub.stepCurrent",
    defaultMessage: "current step",
    description: "Step state",
  },
  readiness: {
    id: "yearend.hub.readiness",
    defaultMessage: "Readiness",
    description: "Heading of the readiness cards",
  },
  card_ready: { id: "yearend.hub.card.ready", defaultMessage: "Ready", description: "Card state" },
  card_attention: {
    id: "yearend.hub.card.attention",
    defaultMessage: "Review",
    description:
      "Card state: can go on, should be reviewed (the glossary keeps “Check” for cheques)",
  },
  card_blocked: {
    id: "yearend.hub.card.blocked",
    defaultMessage: "Fix",
    description: "Card state: blocks generating",
  },
  card_info: { id: "yearend.hub.card.info", defaultMessage: "Note", description: "Card state" },
  fixLink: { id: "yearend.hub.fixLink", defaultMessage: "Open", description: "Fix link" },
  build: {
    id: "yearend.hub.build",
    defaultMessage: "Prepare slips from the year's records",
    description: "Button: build T4A / T5 slips",
  },
  built: {
    id: "yearend.hub.built",
    defaultMessage: "Slips prepared.",
    description: "Status after building",
  },
  review: {
    id: "yearend.hub.review",
    defaultMessage: "Mark as reviewed",
    description: "Button",
  },
  reopen: { id: "yearend.hub.reopen", defaultMessage: "Reopen", description: "Button" },
  generate: {
    id: "yearend.hub.generate",
    defaultMessage: "Generate XML returns",
    description: "Button",
  },
  generateBlocked: {
    id: "yearend.hub.generateBlocked",
    defaultMessage: "Fix the red items first: {items}",
    description: "Why Generate is disabled",
  },
  generateNeedsReview: {
    id: "yearend.hub.generateNeedsReview",
    defaultMessage: "Mark the slips as reviewed before generating.",
    description: "Why Generate is disabled",
  },
  done: { id: "yearend.hub.done", defaultMessage: "Done.", description: "Status after an action" },
  failed: {
    id: "yearend.hub.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic failure",
  },
  unavailable: {
    id: "yearend.hub.unavailable",
    defaultMessage: "The year-end can't be shown right now.",
    description: "Load failure",
  },
  rzAccount: {
    id: "yearend.hub.rzAccount",
    defaultMessage: "T5 filer account (RZ)",
    description: "Field label",
  },
  save: { id: "yearend.hub.save", defaultMessage: "Save", description: "Button" },
  slipsHeading: {
    id: "yearend.hub.slipsHeading",
    defaultMessage: "Slips",
    description: "Heading of the review grids",
  },
  slipTypes: {
    id: "yearend.hub.slipTypes",
    defaultMessage: "Slip types",
    description: "Tabs label",
  },
  holder: { id: "yearend.hub.holder", defaultMessage: "Name", description: "Column" },
  identifier: {
    id: "yearend.hub.identifier",
    defaultMessage: "SIN / BN",
    description: "Column",
  },
  province: { id: "yearend.hub.province", defaultMessage: "Province", description: "Column" },
  box: { id: "yearend.hub.box", defaultMessage: "Box {code}", description: "Column of a box" },
  slipStatus: { id: "yearend.hub.slipStatus", defaultMessage: "Status", description: "Column" },
  actions: { id: "yearend.hub.actions", defaultMessage: "Actions", description: "Column" },
  report_original: {
    id: "yearend.hub.report.original",
    defaultMessage: "Original",
    description: "Slip report type",
  },
  report_amended: {
    id: "yearend.hub.report.amended",
    defaultMessage: "Amended",
    description: "Slip report type",
  },
  report_cancelled: {
    id: "yearend.hub.report.cancelled",
    defaultMessage: "Cancelled",
    description: "Slip report type",
  },
  noSlips: {
    id: "yearend.hub.noSlips",
    defaultMessage: "No {type} slips for this year.",
    description: "Empty grid",
  },
  totals: {
    id: "yearend.hub.totals",
    defaultMessage: "Summary ({count} slips) — computed from the slips",
    description: "Totals row",
  },
  pdf: { id: "yearend.hub.pdf", defaultMessage: "PDF", description: "Link: slip copy" },
  pdfOf: {
    id: "yearend.hub.pdfOf",
    defaultMessage: "PDF copy of {name}",
    description: "Accessible name of the PDF link",
  },
  allCopies: {
    id: "yearend.hub.allCopies",
    defaultMessage: "All {type} copies (PDF)",
    description: "Download link",
  },
  change: { id: "yearend.hub.change", defaultMessage: "Change…", description: "Button" },
  changeOf: {
    id: "yearend.hub.changeOf",
    defaultMessage: "Change the slip of {name}",
    description: "Accessible name",
  },
  cancel: { id: "yearend.hub.cancel", defaultMessage: "Cancel slip…", description: "Button" },
  cancelOf: {
    id: "yearend.hub.cancelOf",
    defaultMessage: "Cancel slip of {name}",
    description: 'Accessible name (starts with the visible "Cancel slip…")',
  },
  changeTitle: {
    id: "yearend.hub.changeTitle",
    defaultMessage: "Change the {type} slip of {name}",
    description: "Dialog title",
  },
  changeFiled: {
    id: "yearend.hub.changeFiled",
    defaultMessage:
      "This slip was filed: saving makes an amended slip (A). The original stays in the history; file the amended return afterwards.",
    description: "Dialog note after generation",
  },
  cancelTitle: {
    id: "yearend.hub.cancelTitle",
    defaultMessage: "Cancel the {type} slip of {name}",
    description: "Dialog title",
  },
  cancelFiled: {
    id: "yearend.hub.cancelFiled",
    defaultMessage:
      "A cancelled slip (C) replaces the filed one; it goes to the CRA with the next amended return.",
    description: "Dialog note",
  },
  cancelOpen: {
    id: "yearend.hub.cancelOpen",
    defaultMessage: "The slip hasn't been filed: it is removed.",
    description: "Dialog note",
  },
  reason: {
    id: "yearend.hub.reason",
    defaultMessage: "Reason (required after filing)",
    description: "Field label",
  },
  close: { id: "yearend.hub.close", defaultMessage: "Close", description: "Dialog close" },
  confirmCancel: {
    id: "yearend.hub.confirmCancel",
    defaultMessage: "Cancel the slip",
    description: "Button",
  },
  filings: {
    id: "yearend.hub.filings",
    defaultMessage: "XML returns and validation",
    description: "Heading",
  },
  noFilings: {
    id: "yearend.hub.noFilings",
    defaultMessage: "No XML return yet: it is written when you generate.",
    description: "Empty filings",
  },
  filingReturn: { id: "yearend.hub.filingReturn", defaultMessage: "Return", description: "Column" },
  reference: { id: "yearend.hub.reference", defaultMessage: "Reference", description: "Column" },
  slipCount: { id: "yearend.hub.slipCount", defaultMessage: "Slips", description: "Column" },
  validation: {
    id: "yearend.hub.validation",
    defaultMessage: "Validation",
    description: "Column",
  },
  valid: {
    id: "yearend.hub.valid",
    defaultMessage: "Valid",
    description: "Validation state",
  },
  invalid: {
    id: "yearend.hub.invalid",
    defaultMessage: "{count, plural, one {# problem} other {# problems}}",
    description: "Validation state",
  },
  notValidated: {
    id: "yearend.hub.notValidated",
    defaultMessage: "Not validated",
    description: "Validation state",
  },
  schemaMissing: {
    id: "yearend.hub.schemaMissing",
    defaultMessage: "The CRA schema of {year} is not installed yet: returns can't be validated.",
    description: "Note",
  },
  validate: { id: "yearend.hub.validate", defaultMessage: "Validate", description: "Button" },
  downloadXml: {
    id: "yearend.hub.downloadXml",
    defaultMessage: "Download {name}",
    description: "Link",
  },
  fileAmendments: {
    id: "yearend.hub.fileAmendments",
    defaultMessage:
      "File the amended {type} return ({count, plural, one {# change} other {# changes}})",
    description: "Button",
  },
  rl1: {
    id: "yearend.hub.rl1",
    defaultMessage: "RL-1 data for Revenu Québec (CSV)",
    description: "Download link",
  },
  downloads: { id: "yearend.hub.downloads", defaultMessage: "Downloads", description: "Heading" },
  issue: {
    id: "yearend.hub.issue",
    defaultMessage: "Issue to employees",
    description: "Button: give the generated slips to the employees (self-service + email)",
  },
  issueHelp: {
    id: "yearend.hub.issueHelp",
    defaultMessage:
      "Each employee sees their own slips in self-service and gets one email with their copies, in their language.",
    description: "Under the Issue button",
  },
  issueSummary: {
    id: "yearend.hub.issueSummary",
    defaultMessage:
      "{issued, plural, one {# slip} other {# slips}} issued to {employees, plural, one {# employee} other {# employees}} ({emailed} by email).",
    description: "What was issued so far",
  },
  issuePending: {
    id: "yearend.hub.issuePending",
    defaultMessage: "{count, plural, one {# slip} other {# slips}} not issued yet.",
    description: "Slips still to issue (new or amended)",
  },
  issued: {
    id: "yearend.hub.issued",
    defaultMessage:
      "Issued {issued, plural, one {# slip} other {# slips}}; {emailed, plural, one {# email} other {# emails}} sent.",
    description: "Status after issuing",
  },
});
