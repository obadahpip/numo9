import { defineMessages } from "@/i18n";

/** Console → UAT sign-off sheet (T-02-T04). */
export const m = defineMessages({
  title: { id: "console.uat.title", defaultMessage: "UAT sign-off sheet", description: "Heading" },
  crumb: {
    id: "console.uat.crumb",
    defaultMessage: "Platform console · UAT",
    description: "Breadcrumb",
  },
  intro: {
    id: "console.uat.intro",
    defaultMessage:
      "One row per acceptance criterion and gap row. Follow the script, add evidence, then record the result. A row is passed only with evidence; a failed row needs a defect link.",
    description: "Under the heading",
  },
  noRuns: {
    id: "console.uat.noRuns",
    defaultMessage: "No UAT run yet. The Numo9 team opens one before acceptance testing starts.",
    description: "Empty state",
  },
  run: { id: "console.uat.run", defaultMessage: "Run", description: "Run picker label" },
  runOption: {
    id: "console.uat.runOption",
    defaultMessage: "{name} (phase {phase})",
    description: "Run picker option",
  },
  loadFailed: {
    id: "console.uat.loadFailed",
    defaultMessage: "We couldn't load the UAT sheet.",
    description: "Error state",
  },
  retry: { id: "console.uat.retry", defaultMessage: "Try again", description: "Button" },
  failed: {
    id: "console.uat.failed",
    defaultMessage: "That didn't save. Try again.",
    description: "Generic save error",
  },
  overall: {
    id: "console.uat.overall",
    defaultMessage:
      "{passed} of {total} passed · {failed} failed · {blocked} blocked · {notStarted} not started",
    description: "Run progress summary",
  },
  ring: {
    id: "console.uat.ring",
    defaultMessage: "{component}: {passed} of {total} passed",
    description: "Accessible name of a component's progress ring",
  },
  ringShort: {
    id: "console.uat.ringShort",
    defaultMessage: "{component} {passed}/{total}",
    description: "Visible caption under a progress ring",
  },
  labelled: {
    id: "console.uat.labelled",
    defaultMessage: "{label}: {value}",
    description: "A label and its value on one line",
  },
  componentName: {
    id: "console.uat.componentName",
    defaultMessage: "Component {component}",
    description: "Group heading",
  },
  gapRows: {
    id: "console.uat.gapRows",
    defaultMessage: "Gap rows (Xero gap closure)",
    description: "Group heading of the gap rows",
  },
  filters: { id: "console.uat.filters", defaultMessage: "Show", description: "Filter group" },
  filterAll: { id: "console.uat.filterAll", defaultMessage: "All rows", description: "Filter" },
  filterMine: { id: "console.uat.filterMine", defaultMessage: "My rows", description: "Filter" },
  filterFailed: { id: "console.uat.filterFailed", defaultMessage: "Failed", description: "Filter" },
  filterBlocked: {
    id: "console.uat.filterBlocked",
    defaultMessage: "Blocked",
    description: "Filter",
  },
  filterTodo: {
    id: "console.uat.filterTodo",
    defaultMessage: "Not started",
    description: "Filter",
  },
  component: {
    id: "console.uat.component",
    defaultMessage: "Component",
    description: "Filter label",
  },
  allComponents: {
    id: "console.uat.allComponents",
    defaultMessage: "All components",
    description: "Filter option",
  },
  search: {
    id: "console.uat.search",
    defaultMessage: "Search ref or criterion",
    description: "Search field",
  },
  noRows: {
    id: "console.uat.noRows",
    defaultMessage: "No rows match these filters.",
    description: "Empty filtered list",
  },
  colRef: { id: "console.uat.colRef", defaultMessage: "Ref", description: "Column" },
  colCriterion: {
    id: "console.uat.colCriterion",
    defaultMessage: "Criterion",
    description: "Column",
  },
  colStatus: { id: "console.uat.colStatus", defaultMessage: "Result", description: "Column" },
  colTester: { id: "console.uat.colTester", defaultMessage: "Tester", description: "Column" },
  open: { id: "console.uat.open", defaultMessage: "Open {ref}", description: "Row toggle" },
  close: { id: "console.uat.close", defaultMessage: "Close {ref}", description: "Row toggle" },
  statusNotStarted: {
    id: "console.uat.status.notStarted",
    defaultMessage: "Not started",
    description: "Row result",
  },
  statusPassed: {
    id: "console.uat.status.passed",
    defaultMessage: "Passed",
    description: "Row result",
  },
  statusFailed: {
    id: "console.uat.status.failed",
    defaultMessage: "Failed",
    description: "Row result",
  },
  statusBlocked: {
    id: "console.uat.status.blocked",
    defaultMessage: "Blocked",
    description: "Row result",
  },
  steps: { id: "console.uat.steps", defaultMessage: "Steps", description: "Script section" },
  testData: {
    id: "console.uat.testData",
    defaultMessage: "Test data",
    description: "Script section",
  },
  expected: {
    id: "console.uat.expected",
    defaultMessage: "Expected result",
    description: "Script section",
  },
  gaps: { id: "console.uat.gaps", defaultMessage: "Gap rows", description: "Script section" },
  script: { id: "console.uat.script", defaultMessage: "Script", description: "Script link" },
  deepLink: {
    id: "console.uat.deepLink",
    defaultMessage: "Open in the environment",
    description: "Link to the screen to test",
  },
  fromScript: {
    id: "console.uat.fromScript",
    defaultMessage: "Criterion from the phase plan (the Plan card says “as v1.0”)",
    description: "Hint on script-defined rows",
  },
  evidence: { id: "console.uat.evidence", defaultMessage: "Evidence", description: "Section" },
  noEvidence: {
    id: "console.uat.noEvidence",
    defaultMessage: "No evidence yet.",
    description: "Empty evidence list",
  },
  paste: {
    id: "console.uat.paste",
    defaultMessage: "Paste a screenshot or text",
    description: "Evidence paste box label",
  },
  pasteHint: {
    id: "console.uat.pasteHint",
    defaultMessage:
      "Press Ctrl+V (⌘V) here: a screenshot is uploaded at once; text is kept until you add it.",
    description: "Hint under the paste box",
  },
  addText: { id: "console.uat.addText", defaultMessage: "Add text", description: "Button" },
  upload: {
    id: "console.uat.upload",
    defaultMessage: "Upload a file (PDF, image, spreadsheet, CSV)",
    description: "File input label",
  },
  link: {
    id: "console.uat.link",
    defaultMessage: "Link (CI run, export, recording)",
    description: "Evidence link field",
  },
  addLink: { id: "console.uat.addLink", defaultMessage: "Add link", description: "Button" },
  removeEvidence: {
    id: "console.uat.removeEvidence",
    defaultMessage: "Remove {name}",
    description: "Button",
  },
  pastedText: {
    id: "console.uat.pastedText",
    defaultMessage: "Pasted text",
    description: "Evidence label",
  },
  result: { id: "console.uat.result", defaultMessage: "Result", description: "Section" },
  pass: { id: "console.uat.pass", defaultMessage: "Pass", description: "Button" },
  fail: { id: "console.uat.fail", defaultMessage: "Fail", description: "Button" },
  block: { id: "console.uat.block", defaultMessage: "Blocked", description: "Button" },
  reset: { id: "console.uat.reset", defaultMessage: "Not started", description: "Button" },
  blockedReason: {
    id: "console.uat.blockedReason",
    defaultMessage: "Blocked because",
    description: "Field",
  },
  reasonClientInput: {
    id: "console.uat.reason.clientInput",
    defaultMessage: "Waiting for client input (doesn't count against GMA)",
    description: "Blocked reason",
  },
  reasonEnvironment: {
    id: "console.uat.reason.environment",
    defaultMessage: "Environment problem",
    description: "Blocked reason",
  },
  reasonDependency: {
    id: "console.uat.reason.dependency",
    defaultMessage: "Depends on a failed row",
    description: "Blocked reason",
  },
  reasonOther: {
    id: "console.uat.reason.other",
    defaultMessage: "Other (say why in the notes)",
    description: "Blocked reason",
  },
  defect: { id: "console.uat.defect", defaultMessage: "Defect link", description: "Field" },
  createDefect: {
    id: "console.uat.createDefect",
    defaultMessage: "Create defect for {ref}",
    description: "Opens a pre-filled GitHub issue (new tab)",
  },
  notes: { id: "console.uat.notes", defaultMessage: "Notes", description: "Field" },
  saveNotes: {
    id: "console.uat.saveNotes",
    defaultMessage: "Save notes and link",
    description: "Button",
  },
  testedBy: {
    id: "console.uat.testedBy",
    defaultMessage: "{status} by {name} on {date}",
    description: "Row result line",
  },
  saved: {
    id: "console.uat.saved",
    defaultMessage: "{ref}: {status}",
    description: "Screen-reader status after a change",
  },
  evidenceAdded: {
    id: "console.uat.evidenceAdded",
    defaultMessage: "Evidence added to {ref}",
    description: "Screen-reader status",
  },
  ci: {
    id: "console.uat.ci",
    defaultMessage: "CI evidence",
    description: "Row section (T-02-T28)",
  },
  ciNone: {
    id: "console.uat.ciNone",
    defaultMessage: "No automated test is linked to this row yet.",
    description: "Empty CI evidence",
  },
  ciSummary: {
    id: "console.uat.ciSummary",
    defaultMessage:
      "{passed} passed · {failed} failed · {skipped} skipped — commit {commit}, {date}",
    description: "Latest CI run linked to the row",
  },
  ciRun: { id: "console.uat.ciRun", defaultMessage: "Open the CI run", description: "Link" },
  ciGreen: { id: "console.uat.ciGreen", defaultMessage: "CI green", description: "Row badge" },
  ciRed: { id: "console.uat.ciRed", defaultMessage: "CI failing", description: "Row badge" },
  ciTest: {
    id: "console.uat.ciTest",
    defaultMessage: "{outcome}: {test}",
    description: "One linked test and its outcome",
  },
  locked: {
    id: "console.uat.locked",
    defaultMessage: "This run is signed off: rows are read-only.",
    description: "Notice on a signed run",
  },
});
