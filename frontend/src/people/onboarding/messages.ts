import { defineMessages } from "@/i18n";

/** The onboarding / offboarding checklist (M-04-T11, wireframe m04-470). Task titles and the
 * accessible row names come from the API in the person's language (M-04-T13 copy). */
export const ckm = defineMessages({
  heading: {
    id: "people.onboarding.checklist.heading",
    defaultMessage: "Checklists",
    description: "Heading of the profile's Onboarding tab",
  },
  loading: {
    id: "people.onboarding.checklist.loading",
    defaultMessage: "Loading the checklists…",
    description: "Loading state",
  },
  failed: {
    id: "people.onboarding.checklist.failed",
    defaultMessage: "The checklists couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "people.onboarding.checklist.retry",
    defaultMessage: "Try again",
    description: "Button",
  },
  empty: {
    id: "people.onboarding.checklist.empty",
    defaultMessage:
      "No checklist yet. One is created from the default template when the worker is activated or terminated.",
    description: "Empty state",
  },
  choose: {
    id: "people.onboarding.checklist.choose",
    defaultMessage: "Checklist",
    description: "Label of the checklist picker",
  },
  option: {
    id: "people.onboarding.checklist.option",
    defaultMessage: "{name} — {kind, select, onboarding {hired} other {last day}} {date}",
    description: "A checklist in the picker",
  },
  template: {
    id: "people.onboarding.checklist.template",
    defaultMessage:
      "Created from the template “{name}” on the {kind, select, onboarding {hire date} other {last day}}, {date}.",
    description: "Where the checklist came from",
  },
  complete: {
    id: "people.onboarding.checklist.complete",
    defaultMessage: "✓ Checklist complete: every required task is done.",
    description: "Notice when the checklist is complete",
  },
  requiredOpen: {
    id: "people.onboarding.checklist.requiredOpen",
    defaultMessage:
      "{count, plural, one {# required task is still open.} other {# required tasks are still open.}}",
    description: "Required tasks left",
  },
  progress: {
    id: "people.onboarding.checklist.progress",
    defaultMessage: "{text} ({percent}%)",
    description: "Progress sentence (from the server) and the percentage",
  },
  filters: {
    id: "people.onboarding.checklist.filters",
    defaultMessage: "Show",
    description: "Accessible name of the filter buttons",
  },
  filter: {
    id: "people.onboarding.checklist.filter",
    defaultMessage: "{filter, select, all {All} mine {Mine} other {Overdue}} ({count})",
    description: "Filter button with its count",
  },
  tasks: {
    id: "people.onboarding.checklist.tasks",
    defaultMessage: "Tasks",
    description: "Accessible name of the task list",
  },
  status: {
    id: "people.onboarding.checklist.status",
    defaultMessage:
      "{status, select, done {✓ Done} skipped {↷ Skipped} overdue {⚠ Overdue {days, plural, one {# day} other {# days}}} other {○ Open}}",
    description: "Task status chip (icon + word, never colour alone)",
  },
  required: {
    id: "people.onboarding.checklist.required",
    defaultMessage: "Required",
    description: "Tag of a required task",
  },
  owner: {
    id: "people.onboarding.checklist.owner",
    defaultMessage: "Assignee: {owner}",
    description: "Owner role of a task",
  },
  due: {
    id: "people.onboarding.checklist.due",
    defaultMessage: "Due {date}",
    description: "Due date of a task",
  },
  doneBy: {
    id: "people.onboarding.checklist.doneBy",
    defaultMessage: "{name} · {date}",
    description: "Who completed or skipped the task, and when",
  },
  noTasks: {
    id: "people.onboarding.checklist.noTasks",
    defaultMessage: "No task matches this filter.",
    description: "Empty filtered list",
  },
  completeTask: {
    id: "people.onboarding.checklist.completeTask",
    defaultMessage: "Complete…",
    description: "Button: open the complete dialog",
  },
  skipTask: {
    id: "people.onboarding.checklist.skipTask",
    defaultMessage: "Skip…",
    description: "Button: open the skip dialog",
  },
  reopen: {
    id: "people.onboarding.checklist.reopen",
    defaultMessage: "Reopen",
    description: "Button",
  },
  actionFor: {
    id: "people.onboarding.checklist.actionFor",
    defaultMessage: "{action, select, complete {Complete} skip {Skip} other {Reopen}} “{task}”",
    description: "Accessible name of a task action",
  },
  dialogTitle: {
    id: "people.onboarding.checklist.dialogTitle",
    defaultMessage: "{action, select, complete {Complete a task} other {Skip a task}}",
    description: "Dialog title",
  },
  note: {
    id: "people.onboarding.checklist.note",
    defaultMessage:
      "{action, select, complete {Note (optional)} other {Why is it skipped? (required)}}",
    description: "Note field label",
  },
  noteRequired: {
    id: "people.onboarding.checklist.noteRequired",
    defaultMessage: "Say why the task is skipped.",
    description: "Inline error",
  },
  cancel: {
    id: "people.onboarding.checklist.cancel",
    defaultMessage: "Cancel",
    description: "Button",
  },
  confirm: {
    id: "people.onboarding.checklist.confirm",
    defaultMessage: "{action, select, complete {Mark as done} other {Skip the task}}",
    description: "Dialog confirm button",
  },
  close: {
    id: "people.onboarding.checklist.close",
    defaultMessage: "Close",
    description: "Dialog close",
  },
  saved: {
    id: "people.onboarding.checklist.saved",
    defaultMessage:
      "“{task}” {action, select, complete {done} skip {skipped} other {reopened}}. {progress}",
    description: "Live announcement after an action, with the new progress sentence",
  },
  actionFailed: {
    id: "people.onboarding.checklist.actionFailed",
    defaultMessage: "The task couldn't be changed.",
    description: "Error",
  },
  readOnly: {
    id: "people.onboarding.checklist.readOnly",
    defaultMessage: "You can see this checklist; changing tasks needs HR access.",
    description: "Notice for read-only people",
  },
});

/** The TD1 helper (M-04-T12, wireframe m04-471) — the profile's Tax tab. Line labels and
 * guidance come from the API in the person's language. */
export const tdm = defineMessages({
  heading: {
    id: "people.onboarding.td1.heading",
    defaultMessage: "TD1 — personal tax credits",
    description: "Heading of the TD1 helper",
  },
  loading: {
    id: "people.onboarding.td1.loading",
    defaultMessage: "Loading the TD1 forms…",
    description: "Loading state",
  },
  failed: {
    id: "people.onboarding.td1.failed",
    defaultMessage: "The TD1 forms couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "people.onboarding.td1.retry", defaultMessage: "Try again", description: "Button" },
  year: { id: "people.onboarding.td1.year", defaultMessage: "Tax year", description: "Label" },
  edition: {
    id: "people.onboarding.td1.edition",
    defaultMessage: "Claim codes from the payroll tables: {edition}.",
    description: "Which edition's claim-code table applies",
  },
  noEdition: {
    id: "people.onboarding.td1.noEdition",
    defaultMessage:
      "No payroll tables for this year yet: the forms can be saved; their claim codes appear once the tables are loaded.",
    description: "When no edition of the year is loaded",
  },
  intro: {
    id: "people.onboarding.td1.intro",
    defaultMessage:
      "Copy each line from the worker's signed form. The total and the claim code update as you type.",
    description: "How to use the helper",
  },
  form: {
    id: "people.onboarding.td1.form",
    defaultMessage: "{form} {year}",
    description: "Form card heading, e.g. TD1ON 2026",
  },
  onFile: {
    id: "people.onboarding.td1.onFile",
    defaultMessage: "{onFile, select, yes {✓ On file} other {○ Not on file}}",
    description: "Form status (icon + word)",
  },
  line: {
    id: "people.onboarding.td1.line",
    defaultMessage: "{line, select, none {{label}} other {Line {line} — {label}}}",
    description: "Label of a form line",
  },
  total: {
    id: "people.onboarding.td1.total",
    defaultMessage: "Total claim amount: {amount}",
    description: "The computed total",
  },
  code: {
    id: "people.onboarding.td1.code",
    defaultMessage:
      "{code, select, E {Claim code E (exempt: no income tax deducted)} X {Above the table: the claim amount itself is used} none {Claim code: not available yet} other {Claim code {code}}}",
    description: "The claim code for the total",
  },
  flags: {
    id: "people.onboarding.td1.flags",
    defaultMessage: "Situations on the form",
    description: "Legend of the flags",
  },
  flag: {
    id: "people.onboarding.td1.flag",
    defaultMessage:
      "{flag, select, multiple_employers {More than one employer or payer} non_resident {Non-resident of Canada} exempt {Total income less than the total claim} other {Prescribed northern zone}}",
    description: "Flag checkbox label",
  },
  additionalTax: {
    id: "people.onboarding.td1.additionalTax",
    defaultMessage: "Additional tax per pay",
    description: "Label",
  },
  signedOn: {
    id: "people.onboarding.td1.signedOn",
    defaultMessage: "Signed on",
    description: "Label",
  },
  save: {
    id: "people.onboarding.td1.save",
    defaultMessage: "Save {form}",
    description: "Button",
  },
  saving: { id: "people.onboarding.td1.saving", defaultMessage: "Saving…", description: "Button" },
  saved: {
    id: "people.onboarding.td1.saved",
    defaultMessage: "{form} saved: total {amount}, claim code {code}.",
    description: "Live status after saving",
  },
  savedNoCode: {
    id: "people.onboarding.td1.savedNoCode",
    defaultMessage: "{form} saved: total {amount}.",
    description: "Live status after saving without a claim code yet",
  },
  saveFailed: {
    id: "people.onboarding.td1.saveFailed",
    defaultMessage: "{form} couldn't be saved: {reason}",
    description: "Error",
  },
  signed: {
    id: "people.onboarding.td1.signed",
    defaultMessage: "Signed copies ({count})",
    description: "Signed copies of the form",
  },
  upload: {
    id: "people.onboarding.td1.upload",
    defaultMessage: "Upload the signed {form}",
    description: "Button / file input label",
  },
  uploadFirst: {
    id: "people.onboarding.td1.uploadFirst",
    defaultMessage: "Save the form first, then upload its signed copy.",
    description: "Why upload is unavailable",
  },
  uploaded: {
    id: "people.onboarding.td1.uploaded",
    defaultMessage: "{name} attached to {form}.",
    description: "Live status after an upload",
  },
  uploadFailed: {
    id: "people.onboarding.td1.uploadFailed",
    defaultMessage: "{name} couldn't be attached.",
    description: "Error",
  },
  readOnly: {
    id: "people.onboarding.td1.readOnly",
    defaultMessage: "You can see the TD1 forms; changing them needs HR access.",
    description: "Notice for read-only people",
  },
});

/** The offboarding wizard (M-04-T09, wireframe m04-472). */
export const obm = defineMessages({
  title: {
    id: "people.onboarding.offboarding.title",
    defaultMessage: "Offboard {name}",
    description: "Heading of the offboarding wizard",
  },
  steps: {
    id: "people.onboarding.offboarding.steps",
    defaultMessage: "Offboarding steps",
    description: "Accessible name of the stepper",
  },
  step: {
    id: "people.onboarding.offboarding.step",
    defaultMessage:
      "{step, select, last_day {Last day and reason} final_pay {Final pay} access {Access and equipment} roe {ROE and documents} other {Review}}",
    description: "A step of the offboarding wizard",
  },
  stepItem: {
    id: "people.onboarding.offboarding.stepItem",
    defaultMessage: "{done, select, yes {✓ } other {}}{position} {name}",
    description: "A step in the stepper (✓ when done)",
  },
  progress: {
    id: "people.onboarding.offboarding.progress",
    defaultMessage: "Step {current} of {total}: {name}",
    description: "Polite announcement when the step changes",
  },
  loading: {
    id: "people.onboarding.offboarding.loading",
    defaultMessage: "Loading the offboarding…",
    description: "Loading state",
  },
  failed: {
    id: "people.onboarding.offboarding.failed",
    defaultMessage: "The offboarding couldn't be loaded.",
    description: "Error state",
  },
  unavailable: {
    id: "people.onboarding.offboarding.unavailable",
    defaultMessage: "{name} was never hired (draft): there is nothing to offboard.",
    description: "Wizard not available for a draft worker",
  },
  lastDay: {
    id: "people.onboarding.offboarding.lastDay",
    defaultMessage: "Last day of work",
    description: "Date field",
  },
  lastDayHint: {
    id: "people.onboarding.offboarding.lastDayHint",
    defaultMessage: "The last day worked or paid. It becomes the termination date.",
    description: "Hint of the last day",
  },
  reason: {
    id: "people.onboarding.offboarding.reason",
    defaultMessage: "Reason for the Record of Employment",
    description: "Select of the ROE reason code (block 16)",
  },
  reasonPlaceholder: {
    id: "people.onboarding.offboarding.reasonPlaceholder",
    defaultMessage: "Choose a reason",
    description: "Empty option of the reason select",
  },
  reasonOption: {
    id: "people.onboarding.offboarding.reasonOption",
    defaultMessage: "{code} — {name}",
    description: "A ROE reason code in the select",
  },
  note: {
    id: "people.onboarding.offboarding.note",
    defaultMessage: "Note",
    description: "Free text kept with the termination",
  },
  noteRequired: {
    id: "people.onboarding.offboarding.noteRequired",
    defaultMessage: "Reason {code} needs an explanation: add a note.",
    description: "Inline error when the reason needs a comment",
  },
  required: {
    id: "people.onboarding.offboarding.required",
    defaultMessage: "Enter the last day and choose a reason.",
    description: "Inline error of step 1",
  },
  summary: {
    id: "people.onboarding.offboarding.summary",
    defaultMessage: "Last day of work {day} · reason for the ROE: {code}",
    description: "Summary of step 1 shown on the next steps",
  },
  finalRun: {
    id: "people.onboarding.offboarding.finalRun",
    defaultMessage: "Off-cycle run draft — Final pay, pay date {date}",
    description: "What the final pay will be",
  },
  existingRun: {
    id: "people.onboarding.offboarding.existingRun",
    defaultMessage: "Final pay run {number} already exists ({status}).",
    description: "A termination run of the worker exists",
  },
  payDate: {
    id: "people.onboarding.offboarding.payDate",
    defaultMessage: "Pay date",
    description: "Date field of the final pay",
  },
  regularPay: {
    id: "people.onboarding.offboarding.regularPay",
    defaultMessage:
      "{run, select, none {Regular earnings to the last day are paid by the regular run of that pay period (prorated).} other {Regular earnings to the last day are paid by regular run {run} (prorated).}}",
    description: "Where the earnings up to the last day are paid",
  },
  vacation: {
    id: "people.onboarding.offboarding.vacation",
    defaultMessage:
      "Vacation pay payout — balance {amount} ({days} days, {policy}). Employment standards require it: the final pay includes it.",
    description: "Vacation payout line",
  },
  noVacation: {
    id: "people.onboarding.offboarding.noVacation",
    defaultMessage: "No vacation pay balance accrues from pay runs for this employee.",
    description: "No vacation policy accruing per period",
  },
  deductions: {
    id: "people.onboarding.offboarding.deductions",
    defaultMessage:
      "Deductions (CPP, EI, income tax by the bonus method) are calculated when Payroll calculates the run.",
    description: "Note about deductions",
  },
  severance: {
    id: "people.onboarding.offboarding.severance",
    defaultMessage: "Severance pay",
    description: "Amount field",
  },
  payInLieu: {
    id: "people.onboarding.offboarding.payInLieu",
    defaultMessage: "Pay in lieu of notice",
    description: "Amount field",
  },
  hoursAfter: {
    id: "people.onboarding.offboarding.hoursAfter",
    defaultMessage:
      "⚠ Review: {hours} h are on a timesheet after the last day. Remove them or change the last day.",
    description: "Warning: timesheet hours after the last day",
  },
  terminatedRule: {
    id: "people.onboarding.offboarding.terminatedRule",
    defaultMessage:
      "A terminated employee can't be added to a regular run after the last day; the off-cycle final run is allowed.",
    description: "Rule reminder",
  },
  contractor: {
    id: "people.onboarding.offboarding.contractor",
    defaultMessage:
      "A contractor has no final pay run and no Record of Employment: pay the last invoice through bills.",
    description: "Contractor case",
  },
  accessRevoked: {
    id: "people.onboarding.offboarding.accessRevoked",
    defaultMessage: "System access revoked",
    description: "Checkbox (ticks the checklist task)",
  },
  equipmentReturned: {
    id: "people.onboarding.offboarding.equipmentReturned",
    defaultMessage: "Equipment returned",
    description: "Checkbox (ticks the checklist task)",
  },
  selfService: {
    id: "people.onboarding.offboarding.selfService",
    defaultMessage:
      "Self-service ends on {date} (last day + {days} days). Tax slips stay available in the employee's documents.",
    description: "When self-service access ends",
  },
  createRoe: {
    id: "people.onboarding.offboarding.createRoe",
    defaultMessage: "Start the Record of Employment draft (block 16 reason {code})",
    description: "Checkbox",
  },
  roeHint: {
    id: "people.onboarding.offboarding.roeHint",
    defaultMessage:
      "Insurable hours and earnings come from the pay history; the ROE is due 5 days after the end of the final pay period.",
    description: "Hint of the ROE step",
  },
  existingRoe: {
    id: "people.onboarding.offboarding.existingRoe",
    defaultMessage: "An ROE in progress exists (reason {code}): it is kept.",
    description: "An ROE in draft or ready exists",
  },
  creates: {
    id: "people.onboarding.offboarding.creates",
    defaultMessage: "What completing creates",
    description: "Heading of the review list",
  },
  createsRun: {
    id: "people.onboarding.offboarding.createsRun",
    defaultMessage: "Final pay — off-cycle run draft; Payroll prepares it like any run",
    description: "Review item",
  },
  createsRoe: {
    id: "people.onboarding.offboarding.createsRoe",
    defaultMessage:
      "ROE draft (block 16 reason {code}) with insurable earnings from the pay history",
    description: "Review item",
  },
  createsChecklist: {
    id: "people.onboarding.offboarding.createsChecklist",
    defaultMessage: "Offboarding checklist: return equipment, revoke access, exit interview",
    description: "Review item",
  },
  createsStatus: {
    id: "people.onboarding.offboarding.createsStatus",
    defaultMessage: "Status → Terminated on {day}; the employment period is closed with the reason",
    description: "Review item",
  },
  completionRule: {
    id: "people.onboarding.offboarding.completionRule",
    defaultMessage:
      "Offboarding is complete when the final pay is posted and the ROE data is prepared. Until then the checklist shows them as open required tasks.",
    description: "Completion rule",
  },
  back: {
    id: "people.onboarding.offboarding.back",
    defaultMessage: "Back",
    description: "Button",
  },
  next: {
    id: "people.onboarding.offboarding.next",
    defaultMessage: "Next: {name}",
    description: "Button",
  },
  complete: {
    id: "people.onboarding.offboarding.complete",
    defaultMessage: "Complete offboarding",
    description: "Button",
  },
  completing: {
    id: "people.onboarding.offboarding.completing",
    defaultMessage: "Completing…",
    description: "Button while saving",
  },
  refused: {
    id: "people.onboarding.offboarding.refused",
    defaultMessage: "The offboarding couldn't be completed. Fix the fields shown and try again.",
    description: "Error after a refusal",
  },
  done: {
    id: "people.onboarding.offboarding.done",
    defaultMessage: "{name} is offboarded.",
    description: "Success heading",
  },
  doneRun: {
    id: "people.onboarding.offboarding.doneRun",
    defaultMessage: "Open final pay run {number}",
    description: "Link to the run",
  },
  doneRoe: {
    id: "people.onboarding.offboarding.doneRoe",
    defaultMessage: "Open the Record of Employment draft",
    description: "Link to the ROE",
  },
  startRoe: {
    id: "people.onboarding.offboarding.startRoe",
    defaultMessage: "Start the Record of Employment",
    description: "Link to the new-ROE form",
  },
  roeMissing: {
    id: "people.onboarding.offboarding.roeMissing",
    defaultMessage: "The ROE couldn't be prefilled ({blocks}): finish it on the ROE form.",
    description: "ROE not created",
  },
  skipped: {
    id: "people.onboarding.offboarding.skipped",
    defaultMessage:
      "{part, select, final_pay {Final pay} other {Record of Employment}} not created: {why, select, permission {you don't have the payroll permission — Payroll will do it from the checklist} feature {payroll isn't in the organisation's package} contractor {contractors have none} other {not requested}}.",
    description: "A part the wizard skipped",
  },
  backToProfile: {
    id: "people.onboarding.offboarding.backToProfile",
    defaultMessage: "Back to the profile",
    description: "Link",
  },
  entry: {
    id: "people.onboarding.offboarding.entry",
    defaultMessage: "Offboard…",
    description: "Link from the profile's Onboarding tab to the wizard",
  },
  entryDone: {
    id: "people.onboarding.offboarding.entryDone",
    defaultMessage: "Offboarding: final pay run {run} · ROE {roe}",
    description: "State shown on the profile after the wizard",
  },
});
