import { defineMessages } from "@/i18n";

/** Console → CRA payroll tables (N-12-T14). */
export const em = defineMessages({
  title: {
    id: "console.payrollEditions.title",
    defaultMessage: "CRA payroll tables",
    description: "Heading of the console's payroll editions page",
  },
  crumb: {
    id: "console.payrollEditions.crumb",
    defaultMessage: "Platform console · CRA payroll tables",
    description: "Breadcrumb",
  },
  intro: {
    id: "console.payrollEditions.intro",
    defaultMessage:
      "Upload each CRA or Revenu Québec edition from the template, check the validation report and the changes, then activate it from its effective date. Every organisation's payroll uses the edition in force on the pay date.",
    description: "Under the heading",
  },
  templateXlsx: {
    id: "console.payrollEditions.templateXlsx",
    defaultMessage: "Download the template (XLSX)",
    description: "Link",
  },
  templateSchema: {
    id: "console.payrollEditions.templateSchema",
    defaultMessage: "JSON schema",
    description: "Link",
  },
  uploadTitle: {
    id: "console.payrollEditions.uploadTitle",
    defaultMessage: "Upload an edition",
    description: "Section heading",
  },
  dropTitle: {
    id: "console.payrollEditions.dropTitle",
    defaultMessage: "Drop the filled template here",
    description: "Drop zone",
  },
  chooseFile: {
    id: "console.payrollEditions.chooseFile",
    defaultMessage: "Choose a file",
    description: "Button",
  },
  dropHelp: {
    id: "console.payrollEditions.dropHelp",
    defaultMessage: "XLSX, CSV or JSON from the Numo9 edition template, up to 25 MB.",
    description: "Drop zone help",
  },
  uploading: {
    id: "console.payrollEditions.uploading",
    defaultMessage: "Uploading and checking {name}…",
    description: "Status while uploading",
  },
  uploadedValid: {
    id: "console.payrollEditions.uploadedValid",
    defaultMessage:
      "{name} passed every check. Review the changes, then another Platform Owner activates it.",
    description: "After a clean upload",
  },
  uploadedDraft: {
    id: "console.payrollEditions.uploadedDraft",
    defaultMessage:
      "{name} was saved as a draft with {count, plural, one {# problem} other {# problems}}. Fix the file and upload it again, or fix the figures and validate again.",
    description: "After an upload with semantic problems",
  },
  openEdition: {
    id: "console.payrollEditions.openEdition",
    defaultMessage: "Open {name}",
    description: "Link to the edition",
  },
  reportTitle: {
    id: "console.payrollEditions.reportTitle",
    defaultMessage: "Validation report",
    description: "Section heading",
  },
  reportSummary: {
    id: "console.payrollEditions.reportSummary",
    defaultMessage: "{count, plural, one {# problem to fix} other {# problems to fix}}",
    description: "Count of problems",
  },
  reportClean: {
    id: "console.payrollEditions.reportClean",
    defaultMessage: "No problems: every check passed.",
    description: "Validation report without problems",
  },
  colSheet: {
    id: "console.payrollEditions.colSheet",
    defaultMessage: "Sheet",
    description: "Column",
  },
  colRow: { id: "console.payrollEditions.colRow", defaultMessage: "Row", description: "Column" },
  colField: {
    id: "console.payrollEditions.colField",
    defaultMessage: "Field",
    description: "Column",
  },
  colError: {
    id: "console.payrollEditions.colError",
    defaultMessage: "What to fix",
    description: "Column",
  },
  noRow: {
    id: "console.payrollEditions.noRow",
    defaultMessage: "Whole sheet",
    description: "Problem not tied to a row",
  },
  listTitle: {
    id: "console.payrollEditions.listTitle",
    defaultMessage: "Editions",
    description: "Section heading",
  },
  empty: {
    id: "console.payrollEditions.empty",
    defaultMessage: "No editions yet. Download the template, fill it in and upload it above.",
    description: "Empty list",
  },
  colEdition: {
    id: "console.payrollEditions.colEdition",
    defaultMessage: "Edition",
    description: "Column",
  },
  colStatus: {
    id: "console.payrollEditions.colStatus",
    defaultMessage: "Status",
    description: "Column",
  },
  colInForce: {
    id: "console.payrollEditions.colInForce",
    defaultMessage: "In force",
    description: "Column",
  },
  colProblems: {
    id: "console.payrollEditions.colProblems",
    defaultMessage: "Problems",
    description: "Column",
  },
  colUploaded: {
    id: "console.payrollEditions.colUploaded",
    defaultMessage: "Uploaded by",
    description: "Column",
  },
  fromDate: {
    id: "console.payrollEditions.fromDate",
    defaultMessage: "From {from}",
    description: "Open-ended period",
  },
  period: {
    id: "console.payrollEditions.period",
    defaultMessage: "{from} to {until}",
    description: "Period; until is the last day",
  },
  notInForce: {
    id: "console.payrollEditions.notInForce",
    defaultMessage: "Not yet — planned from {from}",
    description: "Draft or validated edition",
  },
  replaced: {
    id: "console.payrollEditions.replaced",
    defaultMessage: "Replaced before it applied",
    description: "Edition superseded with an empty period",
  },
  unconfirmed: {
    id: "console.payrollEditions.unconfirmed",
    defaultMessage: "Figures not confirmed",
    description: "Badge: metadata confirmed is not yes",
  },
  loadFailed: {
    id: "console.payrollEditions.loadFailed",
    defaultMessage: "We couldn't load the payroll editions",
    description: "Error",
  },
  retry: { id: "console.payrollEditions.retry", defaultMessage: "Try again", description: "Retry" },
  failed: {
    id: "console.payrollEditions.failed",
    defaultMessage: "That didn't work. Try again in a moment.",
    description: "Generic error",
  },
  back: {
    id: "console.payrollEditions.back",
    defaultMessage: "All editions",
    description: "Link back to the list",
  },
  facts: {
    id: "console.payrollEditions.facts",
    defaultMessage: "About this edition",
    description: "Section",
  },
  taxYear: {
    id: "console.payrollEditions.taxYear",
    defaultMessage: "Tax year",
    description: "Fact",
  },
  effective: {
    id: "console.payrollEditions.effective",
    defaultMessage: "Effective",
    description: "Fact",
  },
  file: { id: "console.payrollEditions.file", defaultMessage: "File", description: "Fact" },
  uploadedBy: {
    id: "console.payrollEditions.uploadedBy",
    defaultMessage: "{name} on {date}",
    description: "Who did it and when",
  },
  uploaded: {
    id: "console.payrollEditions.uploaded",
    defaultMessage: "Uploaded",
    description: "Fact",
  },
  activated: {
    id: "console.payrollEditions.activated",
    defaultMessage: "Activated",
    description: "Fact",
  },
  system: {
    id: "console.payrollEditions.system",
    defaultMessage: "the system (fixture load)",
    description: "Activation without a person",
  },
  source: { id: "console.payrollEditions.source", defaultMessage: "Source", description: "Fact" },
  notes: { id: "console.payrollEditions.notes", defaultMessage: "Notes", description: "Fact" },
  diffTitle: {
    id: "console.payrollEditions.diffTitle",
    defaultMessage: "Changes",
    description: "Section heading of the diff viewer",
  },
  diffAgainst: {
    id: "console.payrollEditions.diffAgainst",
    defaultMessage: "Compared with {name}, the edition in force before it.",
    description: "Diff baseline",
  },
  diffFirst: {
    id: "console.payrollEditions.diffFirst",
    defaultMessage: "No earlier edition: every figure is new.",
    description: "Diff without baseline",
  },
  diffCounts: {
    id: "console.payrollEditions.diffCounts",
    defaultMessage:
      "{changed, plural, one {# value changed} other {# values changed}} · {added} added · {removed} removed",
    description: "Diff summary",
  },
  diffNone: {
    id: "console.payrollEditions.diffNone",
    defaultMessage: "No figure differs from the previous edition.",
    description: "Empty diff",
  },
  showAll: {
    id: "console.payrollEditions.showAll",
    defaultMessage: "Show all {count} rows",
    description: "Expand a long diff",
  },
  colFigure: {
    id: "console.payrollEditions.colFigure",
    defaultMessage: "Figure",
    description: "Column",
  },
  colBefore: {
    id: "console.payrollEditions.colBefore",
    defaultMessage: "Before",
    description: "Column",
  },
  colAfter: {
    id: "console.payrollEditions.colAfter",
    defaultMessage: "After",
    description: "Column",
  },
  colChange: {
    id: "console.payrollEditions.colChange",
    defaultMessage: "Change",
    description: "Column",
  },
  changed: {
    id: "console.payrollEditions.changed",
    defaultMessage: "Changed",
    description: "Change kind",
  },
  added: {
    id: "console.payrollEditions.added",
    defaultMessage: "Added",
    description: "Change kind",
  },
  removed: {
    id: "console.payrollEditions.removed",
    defaultMessage: "Removed",
    description: "Change kind",
  },
  blank: { id: "console.payrollEditions.blank", defaultMessage: "(none)", description: "No value" },
  sectionFederal: {
    id: "console.payrollEditions.sectionFederal",
    defaultMessage: "Federal brackets",
    description: "Diff section",
  },
  sectionProvinces: {
    id: "console.payrollEditions.sectionProvinces",
    defaultMessage: "Provincial brackets",
    description: "Diff section",
  },
  sectionProvincialConstants: {
    id: "console.payrollEditions.sectionProvincialConstants",
    defaultMessage: "Provincial constants",
    description: "Diff section",
  },
  sectionStatutory: {
    id: "console.payrollEditions.sectionStatutory",
    defaultMessage: "CPP, EI, QPP and QPIP",
    description: "Diff section",
  },
  sectionMisc: {
    id: "console.payrollEditions.sectionMisc",
    defaultMessage: "Federal figures",
    description: "Diff section",
  },
  sectionClaimCodes: {
    id: "console.payrollEditions.sectionClaimCodes",
    defaultMessage: "Claim codes",
    description: "Diff section",
  },
  actions: {
    id: "console.payrollEditions.actions",
    defaultMessage: "Actions",
    description: "Section",
  },
  validate: {
    id: "console.payrollEditions.validate",
    defaultMessage: "Validate again",
    description: "Button",
  },
  reopen: {
    id: "console.payrollEditions.reopen",
    defaultMessage: "Reopen as draft",
    description: "Button",
  },
  delete: {
    id: "console.payrollEditions.delete",
    defaultMessage: "Delete draft",
    description: "Button",
  },
  deleteTitle: {
    id: "console.payrollEditions.deleteTitle",
    defaultMessage: "Delete {name}?",
    description: "Confirm dialog title",
  },
  deleteBody: {
    id: "console.payrollEditions.deleteBody",
    defaultMessage:
      "The draft and its figures are deleted. You can upload the file again afterwards.",
    description: "Confirm dialog body",
  },
  activate: {
    id: "console.payrollEditions.activate",
    defaultMessage: "Activate…",
    description: "Button",
  },
  activateTitle: {
    id: "console.payrollEditions.activateTitle",
    defaultMessage: "Activate {name}",
    description: "Dialog title",
  },
  activateBody: {
    id: "console.payrollEditions.activateBody",
    defaultMessage:
      "From the effective date, every organisation's payroll uses this edition for pay dates on or after it. Draft pay runs are recalculated; posted runs never change.",
    description: "Dialog body",
  },
  effectiveDate: {
    id: "console.payrollEditions.effectiveDate",
    defaultMessage: "Effective date",
    description: "Field",
  },
  effectiveHint: {
    id: "console.payrollEditions.effectiveHint",
    defaultMessage: "In tax year {year}. The edition's own date is {date}.",
    description: "Field hint",
  },
  supersedes: {
    id: "console.payrollEditions.supersedes",
    defaultMessage: "{name} stays in force for pay dates before this day.",
    description: "Activation summary",
  },
  confirmActivate: {
    id: "console.payrollEditions.confirmActivate",
    defaultMessage: "Activate from {date}",
    description: "Dialog primary button",
  },
  cancel: { id: "console.payrollEditions.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "console.payrollEditions.close", defaultMessage: "Close", description: "Button" },
  twoPerson: {
    id: "console.payrollEditions.twoPerson",
    defaultMessage:
      "You uploaded this edition, so another Platform Owner reviews the figures and activates it.",
    description: "Two-person rule note",
  },
  activatedDone: {
    id: "console.payrollEditions.activatedDone",
    defaultMessage: "{name} is active from {date}.",
    description: "Status after activation",
  },
  validatedDone: {
    id: "console.payrollEditions.validatedDone",
    defaultMessage: "Validated again: {status}.",
    description: "Status after validating",
  },
  notFound: {
    id: "console.payrollEditions.notFound",
    defaultMessage: "We can't find that edition",
    description: "Detail 404 title",
  },
  notFoundBody: {
    id: "console.payrollEditions.notFoundBody",
    defaultMessage: "It may have been deleted (only drafts can be). The list shows every edition.",
    description: "Detail 404 body",
  },
  loading: {
    id: "console.payrollEditions.loading",
    defaultMessage: "Loading the edition…",
    description: "Loading",
  },
});
