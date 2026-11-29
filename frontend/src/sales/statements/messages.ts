import { defineMessages } from "@/i18n";

/** The statement run wizard (D-07-T12): choose contacts, preview, send. */
export const srm = defineMessages({
  title: {
    id: "sales.statementRun.title",
    defaultMessage: "Send statements",
    description: "Heading of the statement run wizard",
  },
  intro: {
    id: "sales.statementRun.intro",
    defaultMessage:
      "Email a PDF statement to many customers at once. Each one's total is its aged receivables total on the date.",
    description: "Explanation under the heading",
  },
  stepsLabel: {
    id: "sales.statementRun.stepsLabel",
    defaultMessage: "Steps",
    description: "Accessible name of the wizard's step list",
  },
  stepChoose: {
    id: "sales.statementRun.stepChoose",
    defaultMessage: "1. Choose",
    description: "Wizard step",
  },
  stepPreview: {
    id: "sales.statementRun.stepPreview",
    defaultMessage: "2. Preview",
    description: "Wizard step",
  },
  stepSend: {
    id: "sales.statementRun.stepSend",
    defaultMessage: "3. Send",
    description: "Wizard step",
  },
  kind: { id: "sales.statementRun.kind", defaultMessage: "Statement", description: "Field" },
  outstanding: {
    id: "sales.statementRun.outstanding",
    defaultMessage: "Outstanding (open items as at the date)",
    description: "Statement type",
  },
  activity: {
    id: "sales.statementRun.activity",
    defaultMessage: "Activity (everything between two dates)",
    description: "Statement type",
  },
  asAt: { id: "sales.statementRun.asAt", defaultMessage: "As at", description: "Field" },
  from: { id: "sales.statementRun.from", defaultMessage: "From", description: "Field" },
  to: { id: "sales.statementRun.to", defaultMessage: "To", description: "Field" },
  who: { id: "sales.statementRun.who", defaultMessage: "Customers", description: "Field" },
  allWithBalance: {
    id: "sales.statementRun.allWithBalance",
    defaultMessage: "Every customer with a balance who gets statements by email",
    description: "Option",
  },
  chosen: {
    id: "sales.statementRun.chosen",
    defaultMessage: "The customers I choose",
    description: "Option",
  },
  search: {
    id: "sales.statementRun.search",
    defaultMessage: "Find a customer",
    description: "Search field of the customer list",
  },
  selectAll: {
    id: "sales.statementRun.selectAll",
    defaultMessage: "Select all shown",
    description: "Button",
  },
  clear: { id: "sales.statementRun.clear", defaultMessage: "Clear", description: "Button" },
  selected: {
    id: "sales.statementRun.selected",
    defaultMessage: "{count, plural, one {# customer} other {# customers}} chosen",
    description: "How many customers are chosen",
  },
  customersFailed: {
    id: "sales.statementRun.customersFailed",
    defaultMessage: "The customers couldn't be loaded.",
    description: "Error",
  },
  includeZero: {
    id: "sales.statementRun.includeZero",
    defaultMessage: "Include customers who owe nothing",
    description: "Checkbox",
  },
  next: { id: "sales.statementRun.next", defaultMessage: "Preview", description: "Button" },
  back: { id: "sales.statementRun.back", defaultMessage: "Back", description: "Button" },
  chooseSome: {
    id: "sales.statementRun.chooseSome",
    defaultMessage: "Choose at least one customer.",
    description: "Error",
  },
  failed: {
    id: "sales.statementRun.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Error",
  },
  previewTitle: {
    id: "sales.statementRun.previewTitle",
    defaultMessage: "Who gets a statement",
    description: "Caption of the preview table",
  },
  summary: {
    id: "sales.statementRun.summary",
    defaultMessage:
      "{ready, plural, one {# statement} other {# statements}} ready to send, {skipped, plural, =0 {none skipped} one {# skipped} other {# skipped}}.",
    description: "Counts of the preview",
  },
  colCustomer: {
    id: "sales.statementRun.colCustomer",
    defaultMessage: "Customer",
    description: "Column",
  },
  colDue: { id: "sales.statementRun.colDue", defaultMessage: "Amount due", description: "Column" },
  colTo: { id: "sales.statementRun.colTo", defaultMessage: "Sent to", description: "Column" },
  colStatus: {
    id: "sales.statementRun.colStatus",
    defaultMessage: "Status",
    description: "Column",
  },
  ready: { id: "sales.statementRun.ready", defaultMessage: "Ready", description: "Row status" },
  sent: { id: "sales.statementRun.sent", defaultMessage: "Sent", description: "Row status" },
  rowFailed: {
    id: "sales.statementRun.rowFailed",
    defaultMessage: "Failed: {reason}",
    description: "Row status",
  },
  skipped: {
    id: "sales.statementRun.skipped",
    defaultMessage: "Skipped: {reason}",
    description: "Row status",
  },
  rsStatementsOff: {
    id: "sales.statementRun.rs.statementsOff",
    defaultMessage: "doesn't get statements by email",
    description: "Skip reason",
  },
  rsNoBalance: {
    id: "sales.statementRun.rs.noBalance",
    defaultMessage: "owes nothing on the date",
    description: "Skip reason",
  },
  rsNoRecipient: {
    id: "sales.statementRun.rs.noRecipient",
    defaultMessage: "nobody is marked for emails",
    description: "Skip reason",
  },
  send: {
    id: "sales.statementRun.send",
    defaultMessage: "{count, plural, one {Send # statement} other {Send # statements}}",
    description: "Button",
  },
  sending: {
    id: "sales.statementRun.sending",
    defaultMessage: "Sending…",
    description: "Busy button / status while a background run goes",
  },
  running: {
    id: "sales.statementRun.running",
    defaultMessage: "Sending in the background: you can leave this page, the job tray follows it.",
    description: "A large run goes on as a background job",
  },
  done: {
    id: "sales.statementRun.done",
    defaultMessage:
      "{sent, plural, one {# statement sent} other {# statements sent}}, {skipped, plural, =0 {none skipped} one {# skipped} other {# skipped}}, {failed, plural, =0 {none failed} one {# failed} other {# failed}}.",
    description: "Result of the run",
  },
  runFailed: {
    id: "sales.statementRun.runFailed",
    defaultMessage: "The run stopped before the end. The statements sent so far are listed.",
    description: "The run failed",
  },
  another: {
    id: "sales.statementRun.another",
    defaultMessage: "Start another run",
    description: "Button",
  },
  remindersLink: {
    id: "sales.statementRun.remindersLink",
    defaultMessage: "Invoice reminders",
    description: "Link to the reminder schedule",
  },
});
