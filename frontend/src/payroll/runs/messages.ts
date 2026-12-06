import { defineMessages } from "@/i18n";

/** Pay-run wizard steps 4–5 (N-02-T18): approve and post, summary rail, result card. */
export const rm = defineMessages({
  title: {
    id: "payroll.run.title",
    defaultMessage: "Pay run {number} · {period}",
    description: "Heading of a pay run: its number and pay period",
  },
  stepsLabel: {
    id: "payroll.run.stepsLabel",
    defaultMessage: "Pay run steps",
    description: "Accessible name of the five-step stepper",
  },
  stepPeriod: { id: "payroll.run.stepPeriod", defaultMessage: "Period", description: "Step 1" },
  stepHours: {
    id: "payroll.run.stepHours",
    defaultMessage: "Hours & earnings",
    description: "Step 2",
  },
  stepReview: { id: "payroll.run.stepReview", defaultMessage: "Review", description: "Step 3" },
  stepApprove: { id: "payroll.run.stepApprove", defaultMessage: "Approve", description: "Step 4" },
  stepPost: { id: "payroll.run.stepPost", defaultMessage: "Post & pay", description: "Step 5" },
  stepStatus: {
    id: "payroll.run.stepStatus",
    defaultMessage: "Step {step} of 5: {name}",
    description: "Announced when the current step changes",
  },
  stepDone: {
    id: "payroll.run.stepDone",
    defaultMessage: "{name} (done)",
    description: "Accessible label of a completed step",
  },
  earlierSteps: {
    id: "payroll.run.earlierSteps",
    defaultMessage:
      "This run is {status}. The review step (variances and the per-employee breakdown) opens here once the statutory calculation is built; the run waits for it before it can be submitted for approval.",
    description: "Shown on step 3 (review, N-02-T17, comes with the statutory engine N-04)",
  },
  loading: {
    id: "payroll.run.loading",
    defaultMessage: "Loading the pay run…",
    description: "Shown while the run loads",
  },
  unavailable: {
    id: "payroll.run.unavailable",
    defaultMessage: "The pay run can't be shown right now. Try again in a moment.",
    description: "Error when the run can't be loaded",
  },
  // Summary rail
  railTitle: {
    id: "payroll.run.railTitle",
    defaultMessage: "Run summary",
    description: "Heading of the summary rail",
  },
  railSubtitle: {
    id: "payroll.run.railSubtitle",
    defaultMessage: "{employees, plural, one {# employee} other {# employees}} · paid {payDate}",
    description: "Under the rail heading",
  },
  gross: { id: "payroll.run.gross", defaultMessage: "Gross pay", description: "Rail row" },
  deductions: {
    id: "payroll.run.deductions",
    defaultMessage: "Employee deductions",
    description: "Rail row",
  },
  net: {
    id: "payroll.run.net",
    defaultMessage: "Take-home pay (net)",
    description: "Rail row: net pay in plain language",
  },
  employer: {
    id: "payroll.run.employer",
    defaultMessage: "Employer cost",
    description: "Rail row: employer contributions",
  },
  cashNeeded: {
    id: "payroll.run.cashNeeded",
    defaultMessage: "Cash needed",
    description: "Rail row: net pay + remittances",
  },
  approvalAmount: {
    id: "payroll.run.approvalAmount",
    defaultMessage: "Approval amount (gross + employer cost)",
    description: "Rail row",
  },
  staleWarning: {
    id: "payroll.run.staleWarning",
    defaultMessage:
      "Out of date: the figures changed after the calculation. Recalculate before approving.",
    description: "Rail warning when the run changed after calculation",
  },
  // Step 4 — approve
  approveTitle: {
    id: "payroll.run.approveTitle",
    defaultMessage: "Approve the pay run",
    description: "Heading of step 4",
  },
  submittedBy: {
    id: "payroll.run.submittedBy",
    defaultMessage: "Submitted by {name}",
    description: "Who submitted the run",
  },
  limitBarLabel: {
    id: "payroll.run.limitBarLabel",
    defaultMessage: "Approval amount compared with your limit",
    description: "Accessible name of the limit bar",
  },
  withinLimit: {
    id: "payroll.run.withinLimit",
    defaultMessage:
      "Within your limit: you can approve pay runs up to {limit}. This run is {amount}.",
    description: "Limit indicator, within the limit",
  },
  overLimit: {
    id: "payroll.run.overLimit",
    defaultMessage:
      "You can approve pay runs up to {limit}. This run ({amount}) will be sent to {names} for approval.",
    description: "Limit indicator, over the limit",
  },
  overLimitNobody: {
    id: "payroll.run.overLimitNobody",
    defaultMessage:
      "You can approve pay runs up to {limit}. This run ({amount}) is above everyone's limit: ask an owner to raise a limit in Settings › Approval limits.",
    description: "Over the limit and nobody may approve it",
  },
  noLimit: {
    id: "payroll.run.noLimit",
    defaultMessage:
      "You have no pay-run approval limit, so you can't approve pay runs. {names} can approve this one ({amount}).",
    description: "The user has no approval limit",
  },
  preparerBlocked: {
    id: "payroll.run.preparerBlocked",
    defaultMessage: "You created or submitted this pay run, so someone else has to approve it.",
    description: "Approve disabled for the preparer",
  },
  noPermission: {
    id: "payroll.run.noPermission",
    defaultMessage: "You can see this pay run but not approve it.",
    description: "Approve disabled: no permission",
  },
  approve: { id: "payroll.run.approve", defaultMessage: "Approve run", description: "Button" },
  sendTo: {
    id: "payroll.run.sendTo",
    defaultMessage: "Send to {names}",
    description: "Button: route the run to the next approvers",
  },
  routed: {
    id: "payroll.run.routed",
    defaultMessage: "Sent to {names} for approval. They have been notified.",
    description: "After routing the run",
  },
  approved: {
    id: "payroll.run.approved",
    defaultMessage: "Approved. The run can be posted now.",
    description: "After approving",
  },
  history: {
    id: "payroll.run.history",
    defaultMessage: "Approval history",
    description: "Heading of the approval history",
  },
  historyRow: {
    id: "payroll.run.historyRow",
    defaultMessage: "{action} by {name} on {date}",
    description: "One approval step",
  },
  historyRowReason: {
    id: "payroll.run.historyRowReason",
    defaultMessage: "{action} by {name} on {date}: {reason}",
    description: "One approval step with its reason (sent back)",
  },
  someone: {
    id: "payroll.run.someone",
    defaultMessage: "the system",
    description: "Actor of a step done by a system process",
  },
  // Step 5 — post
  postTitle: {
    id: "payroll.run.postTitle",
    defaultMessage: "Post and pay",
    description: "Heading of step 5",
  },
  postIntro: {
    id: "payroll.run.postIntro",
    defaultMessage:
      "Posting creates one payroll journal for {amount} dated the pay date, {payDate}. It can't be undone: a mistake is corrected with a reversal run.",
    description: "Before posting",
  },
  postButton: { id: "payroll.run.postButton", defaultMessage: "Post run…", description: "Button" },
  confirmTitle: {
    id: "payroll.run.confirmTitle",
    defaultMessage: "Post pay run {number}?",
    description: "Confirmation dialog title",
  },
  confirmSummary: {
    id: "payroll.run.confirmSummary",
    defaultMessage:
      "Posting is permanent. It creates one payroll journal for {amount} dated {payDate} (gross {gross} · net {net} · employer {employer}), for {period}.",
    description: "Confirmation dialog: amount + period",
  },
  confirmLabel: {
    id: "payroll.run.confirmLabel",
    defaultMessage: "Type the run number to confirm: {number}",
    description: "Label of the typed confirmation",
  },
  confirmHint: {
    id: "payroll.run.confirmHint",
    defaultMessage: "The Post button stays off until the text matches exactly.",
    description: "Hint under the typed confirmation",
  },
  confirmPost: {
    id: "payroll.run.confirmPost",
    defaultMessage: "Post {amount}",
    description: "Dialog primary button",
  },
  cancel: { id: "payroll.run.cancel", defaultMessage: "Cancel", description: "Dialog button" },
  close: { id: "payroll.run.close", defaultMessage: "Close", description: "Dialog × label" },
  posting: { id: "payroll.run.posting", defaultMessage: "Posting…", description: "In progress" },
  postedChip: {
    id: "payroll.run.postedChip",
    defaultMessage: "Posted",
    description: "Status chip",
  },
  paidChip: { id: "payroll.run.paidChip", defaultMessage: "Paid", description: "Status chip" },
  voidedChip: {
    id: "payroll.run.voidedChip",
    defaultMessage: "Voided by a reversal",
    description: "Status chip",
  },
  postedLine: {
    id: "payroll.run.postedLine",
    defaultMessage: "Posted {date} by {name} — payroll journal {journal} dated {payDate}.",
    description: "Result card summary",
  },
  postOnce: {
    id: "payroll.run.postOnce",
    defaultMessage:
      "A pay run posts once: Post is off now, and the same request sent again returns this result. Corrections go through a reversal run.",
    description: "Under the result card",
  },
  linkJournal: {
    id: "payroll.run.linkJournal",
    defaultMessage: "Payroll journal {number}",
    description: "Result link",
  },
  linkRegister: {
    id: "payroll.run.linkRegister",
    defaultMessage: "Payroll register",
    description: "Result link",
  },
  linkEft: {
    id: "payroll.run.linkEft",
    defaultMessage: "Direct-deposit file (CPA 005)",
    description: "Result link",
  },
  linkStubs: {
    id: "payroll.run.linkStubs",
    defaultMessage: "Pay stubs",
    description: "Result link",
  },
  availableAfter: {
    id: "payroll.run.availableAfter",
    defaultMessage: "Not available yet — comes with {deliverable}",
    description: "A result link whose feature isn't built yet",
  },
  waitingApproval: {
    id: "payroll.run.waitingApproval",
    defaultMessage: "Waiting for approval: the run can be posted once it is approved.",
    description: "Step 5 before approval",
  },
  noPostPermission: {
    id: "payroll.run.noPostPermission",
    defaultMessage: "You can see this pay run but not post it.",
    description: "Post disabled: no permission",
  },
  alreadyPosted: {
    id: "payroll.run.alreadyPosted",
    defaultMessage: "This run was already posted; here is its result.",
    description: "A repeated post returned the first result",
  },
});
