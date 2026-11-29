import { defineMessages } from "@/i18n";

/** Invoice reminders (D-07-T10, T11): the timeline editor with its preview, an invoice's log. */
export const rem = defineMessages({
  title: {
    id: "sales.reminders.title",
    defaultMessage: "Invoice reminders",
    description: "Heading of the reminder schedule page",
  },
  intro: {
    id: "sales.reminders.intro",
    defaultMessage:
      "Remind customers before and after the due date. Paid, void, disputed and paused invoices are never reminded, nor invoices their credit covers.",
    description: "Explanation under the heading",
  },
  loadFailed: {
    id: "sales.reminders.loadFailed",
    defaultMessage: "The reminder schedule couldn't be loaded. Try again.",
    description: "Error when the schedule doesn't load",
  },
  retry: { id: "sales.reminders.retry", defaultMessage: "Try again", description: "Button" },
  settings: {
    id: "sales.reminders.settings",
    defaultMessage: "Schedule",
    description: "Heading of the schedule settings group",
  },
  name: { id: "sales.reminders.name", defaultMessage: "Name", description: "Field" },
  active: {
    id: "sales.reminders.active",
    defaultMessage: "Send reminders",
    description: "Switch turning the schedule on or off",
  },
  activeHint: {
    id: "sales.reminders.activeHint",
    defaultMessage: "While this is off, nothing is sent to customers.",
    description: "Hint under the switch",
  },
  windowStart: {
    id: "sales.reminders.windowStart",
    defaultMessage: "Send from",
    description: "Start of the sending window (time of day)",
  },
  windowEnd: {
    id: "sales.reminders.windowEnd",
    defaultMessage: "Send until",
    description: "End of the sending window (time of day)",
  },
  windowHint: {
    id: "sales.reminders.windowHint",
    defaultMessage: "In the organisation's time zone ({zone}).",
    description: "Hint under the sending window",
  },
  businessDays: {
    id: "sales.reminders.businessDays",
    defaultMessage: "Business days only (no weekends or statutory holidays)",
    description: "Checkbox",
  },
  dailyCap: {
    id: "sales.reminders.dailyCap",
    defaultMessage: "Reminders a day per customer, at most",
    description: "Field: daily cap per customer",
  },
  timeline: {
    id: "sales.reminders.timeline",
    defaultMessage: "Timeline",
    description: "Heading of the timeline of steps",
  },
  timelineHint: {
    id: "sales.reminders.timelineHint",
    defaultMessage:
      "Drag a step along the line, or select it and use the arrow keys, to change its day.",
    description: "How to move steps on the timeline",
  },
  dueDate: {
    id: "sales.reminders.dueDate",
    defaultMessage: "Due date",
    description: "Marker of the due date on the timeline",
  },
  stepBefore: {
    id: "sales.reminders.stepBefore",
    defaultMessage: "{days, plural, one {# day} other {# days}} before the due date",
    description: "A step before the due date",
  },
  stepOn: {
    id: "sales.reminders.stepOn",
    defaultMessage: "On the due date",
    description: "The step on the due date",
  },
  stepAfter: {
    id: "sales.reminders.stepAfter",
    defaultMessage: "{days, plural, one {# day} other {# days}} after the due date",
    description: "A step after the due date",
  },
  stepMarker: {
    id: "sales.reminders.stepMarker",
    defaultMessage: "Step: {when}",
    description: "Accessible name of a step's marker on the timeline",
  },
  steps: {
    id: "sales.reminders.steps",
    defaultMessage: "Steps",
    description: "Heading of the list of steps",
  },
  noSteps: {
    id: "sales.reminders.noSteps",
    defaultMessage: "No steps yet: add the first one below.",
    description: "Empty list of steps",
  },
  addTitle: {
    id: "sales.reminders.addTitle",
    defaultMessage: "Add a step",
    description: "Heading of the add-step form",
  },
  addDays: { id: "sales.reminders.addDays", defaultMessage: "Days", description: "Field" },
  addWhen: { id: "sales.reminders.addWhen", defaultMessage: "When", description: "Field" },
  before: {
    id: "sales.reminders.before",
    defaultMessage: "before the due date",
    description: "Option of When",
  },
  onDue: {
    id: "sales.reminders.onDue",
    defaultMessage: "on the due date",
    description: "Option of When",
  },
  after: {
    id: "sales.reminders.after",
    defaultMessage: "after the due date",
    description: "Option of When",
  },
  add: { id: "sales.reminders.add", defaultMessage: "Add step", description: "Button" },
  duplicate: {
    id: "sales.reminders.duplicate",
    defaultMessage: "There's already a step on that day by that channel.",
    description: "Error when adding a step that exists",
  },
  outOfRange: {
    id: "sales.reminders.outOfRange",
    defaultMessage: "Choose a day from {min} days before to {max} days after the due date.",
    description: "Error when the day is out of range",
  },
  offset: {
    id: "sales.reminders.offset",
    defaultMessage: "Days from the due date",
    description: "Column / field: negative before, positive after",
  },
  template: { id: "sales.reminders.template", defaultMessage: "Message", description: "Column" },
  channel: { id: "sales.reminders.channel", defaultMessage: "Channel", description: "Column" },
  minAmount: {
    id: "sales.reminders.minAmount",
    defaultMessage: "Minimum owing",
    description: "Column: the step runs only when at least this is owing",
  },
  escalation: {
    id: "sales.reminders.escalation",
    defaultMessage: "Also",
    description: "Column: escalation actions of a step",
  },
  stepActive: { id: "sales.reminders.stepActive", defaultMessage: "On", description: "Column" },
  actions: { id: "sales.reminders.actions", defaultMessage: "Actions", description: "Column" },
  preview: { id: "sales.reminders.preview", defaultMessage: "Preview", description: "Button" },
  remove: { id: "sales.reminders.remove", defaultMessage: "Remove", description: "Button" },
  removeStep: {
    id: "sales.reminders.removeStep",
    defaultMessage: "Remove the step {when}",
    description: "Accessible name of a step's Remove button",
  },
  previewStep: {
    id: "sales.reminders.previewStep",
    defaultMessage: "Preview the step {when}",
    description: "Accessible name of a step's Preview button",
  },
  fieldOf: {
    id: "sales.reminders.fieldOf",
    defaultMessage: "{field} — {when}",
    description: "Accessible name of a step's field: the field and the step",
  },
  tplBefore: {
    id: "sales.reminders.tpl.before",
    defaultMessage: "Due soon",
    description: "Template invoice_reminder_before_due",
  },
  tplDue: {
    id: "sales.reminders.tpl.due",
    defaultMessage: "Due today",
    description: "Template invoice_reminder_due",
  },
  tplOverdue: {
    id: "sales.reminders.tpl.overdue",
    defaultMessage: "Overdue",
    description: "Template invoice_reminder_overdue",
  },
  tplFinal: {
    id: "sales.reminders.tpl.final",
    defaultMessage: "Final reminder",
    description: "Template invoice_reminder_final",
  },
  chEmail: { id: "sales.reminders.ch.email", defaultMessage: "Email", description: "Channel" },
  chSms: {
    id: "sales.reminders.ch.sms",
    defaultMessage: "Text message (not connected)",
    description: "Channel: SMS, recorded only until a provider is connected",
  },
  chWhatsapp: {
    id: "sales.reminders.ch.whatsapp",
    defaultMessage: "WhatsApp (not connected)",
    description: "Channel: WhatsApp, recorded only until a provider is connected",
  },
  escOwner: {
    id: "sales.reminders.esc.owner",
    defaultMessage: "Notify the owner",
    description: "Escalation action",
  },
  escSalesperson: {
    id: "sales.reminders.esc.salesperson",
    defaultMessage: "Notify who raised the invoice",
    description: "Escalation action",
  },
  escHold: {
    id: "sales.reminders.esc.hold",
    defaultMessage: "Put the customer on credit hold",
    description: "Escalation action",
  },
  previewTitle: {
    id: "sales.reminders.previewTitle",
    defaultMessage: "Preview: {when}",
    description: "Heading of the preview panel",
  },
  previewPick: {
    id: "sales.reminders.previewPick",
    defaultMessage: "Choose a step's Preview to see its message.",
    description: "Preview panel before a step is chosen",
  },
  previewWith: {
    id: "sales.reminders.previewWith",
    defaultMessage: "With invoice {number} for {customer}",
    description: "The preview uses a real invoice",
  },
  previewSample: {
    id: "sales.reminders.previewSample",
    defaultMessage: "With sample figures: there's no open invoice yet.",
    description: "The preview uses sample figures",
  },
  previewLanguage: {
    id: "sales.reminders.previewLanguage",
    defaultMessage: "Language",
    description: "Preview language field",
  },
  english: { id: "sales.reminders.english", defaultMessage: "English", description: "Option" },
  french: { id: "sales.reminders.french", defaultMessage: "French", description: "Option" },
  subject: { id: "sales.reminders.subject", defaultMessage: "Subject:", description: "Label" },
  offsetSigned: {
    id: "sales.reminders.offsetSigned",
    defaultMessage: "{offset, number, ::sign-except-zero}",
    description: "A step's day on the timeline: −7, 0, +14",
  },
  previewFailed: {
    id: "sales.reminders.previewFailed",
    defaultMessage: "The preview couldn't be loaded.",
    description: "Preview error",
  },
  save: { id: "sales.reminders.save", defaultMessage: "Save schedule", description: "Button" },
  saving: { id: "sales.reminders.saving", defaultMessage: "Saving…", description: "Busy button" },
  saved: {
    id: "sales.reminders.saved",
    defaultMessage: "Schedule saved.",
    description: "Status after saving",
  },
  saveFailed: {
    id: "sales.reminders.saveFailed",
    defaultMessage: "The schedule wasn't saved. Review the steps and try again.",
    description: "Error when saving fails",
  },
  unsaved: {
    id: "sales.reminders.unsaved",
    defaultMessage: "Unsaved changes",
    description: "Badge when the schedule has changes not saved",
  },
  statementsLink: {
    id: "sales.reminders.statementsLink",
    defaultMessage: "Send statements",
    description: "Link to the statement run wizard",
  },
  // ---- an invoice's reminders (D-07-T11) ----
  invoiceTitle: {
    id: "sales.reminders.invoiceTitle",
    defaultMessage: "Reminders",
    description: "Heading of the invoice's reminders panel",
  },
  invoiceFailed: {
    id: "sales.reminders.invoiceFailed",
    defaultMessage: "The invoice's reminders couldn't be loaded.",
    description: "Error",
  },
  nextUp: {
    id: "sales.reminders.nextUp",
    defaultMessage: "Reminders go out for {amount} still owing.",
    description: "The invoice is eligible for reminders",
  },
  notReminded: {
    id: "sales.reminders.notReminded",
    defaultMessage: "No reminders go out: {reason}",
    description: "The invoice is not reminded, with why",
  },
  noSchedule: {
    id: "sales.reminders.noSchedule",
    defaultMessage: "Reminders are off for this organisation.",
    description: "No active schedule",
  },
  setUp: {
    id: "sales.reminders.setUp",
    defaultMessage: "Set up reminders",
    description: "Link to the schedule page",
  },
  pause: {
    id: "sales.reminders.pause",
    defaultMessage: "Pause reminders",
    description: "Button",
  },
  resume: {
    id: "sales.reminders.resume",
    defaultMessage: "Resume reminders",
    description: "Button",
  },
  paused: {
    id: "sales.reminders.paused",
    defaultMessage: "Reminders paused",
    description: "Badge",
  },
  disputedBadge: {
    id: "sales.reminders.disputedBadge",
    defaultMessage: "Disputed",
    description: "Badge",
  },
  holdBadge: {
    id: "sales.reminders.holdBadge",
    defaultMessage: "Customer on credit hold",
    description: "Badge",
  },
  disputedSince: {
    id: "sales.reminders.disputedSince",
    defaultMessage: "Disputed since {date}: {reason}",
    description: "The dispute",
  },
  dispute: {
    id: "sales.reminders.dispute",
    defaultMessage: "Mark as disputed",
    description: "Button",
  },
  disputeReason: {
    id: "sales.reminders.disputeReason",
    defaultMessage: "What does the customer dispute?",
    description: "Field",
  },
  disputeSave: {
    id: "sales.reminders.disputeSave",
    defaultMessage: "Save dispute",
    description: "Button",
  },
  cancel: { id: "sales.reminders.cancel", defaultMessage: "Cancel", description: "Button" },
  resolve: {
    id: "sales.reminders.resolve",
    defaultMessage: "Resolve dispute",
    description: "Button",
  },
  actionFailed: {
    id: "sales.reminders.actionFailed",
    defaultMessage: "That didn't work. Try again.",
    description: "Error of pause / dispute",
  },
  stepsTitle: {
    id: "sales.reminders.stepsTitle",
    defaultMessage: "Schedule for this invoice",
    description: "Heading of the invoice's steps",
  },
  logTitle: {
    id: "sales.reminders.logTitle",
    defaultMessage: "Reminder log",
    description: "Heading of the invoice's log",
  },
  logEmpty: {
    id: "sales.reminders.logEmpty",
    defaultMessage: "No reminder has gone out for this invoice yet.",
    description: "Empty log",
  },
  colStep: { id: "sales.reminders.colStep", defaultMessage: "Step", description: "Column" },
  colDay: { id: "sales.reminders.colDay", defaultMessage: "Day", description: "Column" },
  colStatus: { id: "sales.reminders.colStatus", defaultMessage: "Status", description: "Column" },
  colTo: { id: "sales.reminders.colTo", defaultMessage: "Sent to", description: "Column" },
  colAmount: { id: "sales.reminders.colAmount", defaultMessage: "Owing", description: "Column" },
  stSent: { id: "sales.reminders.st.sent", defaultMessage: "Sent", description: "Log status" },
  stWouldSend: {
    id: "sales.reminders.st.wouldSend",
    defaultMessage: "Recorded (no provider connected)",
    description: "Log status: a text channel without a provider",
  },
  stSkipped: {
    id: "sales.reminders.st.skipped",
    defaultMessage: "Skipped",
    description: "Log status",
  },
  stFailed: { id: "sales.reminders.st.failed", defaultMessage: "Failed", description: "Status" },
  stDue: { id: "sales.reminders.st.due", defaultMessage: "Due", description: "Step state" },
  stUpcoming: {
    id: "sales.reminders.st.upcoming",
    defaultMessage: "Upcoming",
    description: "Step state",
  },
  skippedBecause: {
    id: "sales.reminders.skippedBecause",
    defaultMessage: "Skipped: {reason}",
    description: "A skipped step with why",
  },
  escalated: {
    id: "sales.reminders.escalated",
    defaultMessage: "Also: {actions}",
    description: "Escalation actions done with a reminder",
  },
  rsNotPosted: {
    id: "sales.reminders.rs.notPosted",
    defaultMessage: "the invoice isn't approved yet",
    description: "Reason",
  },
  rsVoid: {
    id: "sales.reminders.rs.void",
    defaultMessage: "the invoice is void",
    description: "Reason",
  },
  rsPaid: {
    id: "sales.reminders.rs.paid",
    defaultMessage: "the invoice is paid",
    description: "Reason",
  },
  rsDisputed: {
    id: "sales.reminders.rs.disputed",
    defaultMessage: "the customer disputes the invoice",
    description: "Reason",
  },
  rsOptedOut: {
    id: "sales.reminders.rs.optedOut",
    defaultMessage: "the customer asked for no reminders",
    description: "Reason",
  },
  rsPaused: {
    id: "sales.reminders.rs.paused",
    defaultMessage: "reminders are paused for this invoice",
    description: "Reason",
  },
  rsNoDueDate: {
    id: "sales.reminders.rs.noDueDate",
    defaultMessage: "the invoice has no due date",
    description: "Reason",
  },
  rsBelowMinimum: {
    id: "sales.reminders.rs.belowMinimum",
    defaultMessage: "less than the step's minimum is owing",
    description: "Reason",
  },
  rsCreditCovered: {
    id: "sales.reminders.rs.creditCovered",
    defaultMessage: "the customer's unused credit covers it — apply the credit instead",
    description: "Reason",
  },
  rsNoEmail: {
    id: "sales.reminders.rs.noEmail",
    defaultMessage: "nobody at the customer is marked for emails",
    description: "Reason",
  },
  rsNoPhone: {
    id: "sales.reminders.rs.noPhone",
    defaultMessage: "the customer has no valid phone number",
    description: "Reason",
  },
  rsSuperseded: {
    id: "sales.reminders.rs.superseded",
    defaultMessage: "a later step was due the same day",
    description: "Reason",
  },
  rsMissed: {
    id: "sales.reminders.rs.missed",
    defaultMessage: "the step's day had long passed",
    description: "Reason",
  },
  rsOther: {
    id: "sales.reminders.rs.other",
    defaultMessage: "{code}",
    description: "Reason the screen doesn't know: its code",
  },
});
