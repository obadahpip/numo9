import { defineMessages } from "@/i18n";

/** Rate-change, extra-payment and payment-holiday dialogs with their diff (FN-02-T17). */
export const dm = defineMessages({
  actions: {
    id: "finance.schedule.dialog.actions",
    defaultMessage: "Change the schedule",
    description: "Accessible name of the recalculation buttons",
  },
  openRate: {
    id: "finance.schedule.dialog.openRate",
    defaultMessage: "Change rate",
    description: "Button that opens the rate-change dialog",
  },
  openExtra: {
    id: "finance.schedule.dialog.openExtra",
    defaultMessage: "Extra payment",
    description: "Button that opens the extra-payment dialog",
  },
  openHoliday: {
    id: "finance.schedule.dialog.openHoliday",
    defaultMessage: "Payment holiday",
    description: "Button that opens the payment-holiday dialog",
  },
  titleRate: {
    id: "finance.schedule.dialog.titleRate",
    defaultMessage: "Change the rate",
    description: "Dialog title",
  },
  titleExtra: {
    id: "finance.schedule.dialog.titleExtra",
    defaultMessage: "Record an extra payment",
    description: "Dialog title",
  },
  titleHoliday: {
    id: "finance.schedule.dialog.titleHoliday",
    defaultMessage: "Skip payments (payment holiday)",
    description: "Dialog title",
  },
  description: {
    id: "finance.schedule.dialog.description",
    defaultMessage:
      "Posted payments never move. Saving creates a new schedule version with your reason; only the payments after the change are recalculated.",
    description: "Dialog description (rule: posted lines never move)",
  },
  close: { id: "finance.schedule.dialog.close", defaultMessage: "Close", description: "×" },
  cancel: { id: "finance.schedule.dialog.cancel", defaultMessage: "Cancel", description: "Button" },
  save: {
    id: "finance.schedule.dialog.save",
    defaultMessage: "Save version",
    description: "Button: create the new schedule version",
  },
  saving: { id: "finance.schedule.dialog.saving", defaultMessage: "Saving…", description: "Busy" },
  newRate: {
    id: "finance.schedule.dialog.newRate",
    defaultMessage: "New annual rate",
    description: "Field",
  },
  newRateHint: {
    id: "finance.schedule.dialog.newRateHint",
    defaultMessage: "7.49, 7.49 % or 0.0749",
    description: "Hint under the rate field",
  },
  effective: {
    id: "finance.schedule.dialog.effective",
    defaultMessage: "Effective date",
    description: "Field: when the new rate starts",
  },
  kind: {
    id: "finance.schedule.dialog.kind",
    defaultMessage: "Kind",
    description: "Group: one-time or every payment",
  },
  once: {
    id: "finance.schedule.dialog.once",
    defaultMessage: "One time (lump sum)",
    description: "Option",
  },
  recurring: {
    id: "finance.schedule.dialog.recurring",
    defaultMessage: "With every payment",
    description: "Option: a recurring extra",
  },
  amount: { id: "finance.schedule.dialog.amount", defaultMessage: "Amount", description: "Field" },
  withPayment: {
    id: "finance.schedule.dialog.withPayment",
    defaultMessage: "With the payment of",
    description: "Field: the date of the payment the extra goes with",
  },
  firstSkipped: {
    id: "finance.schedule.dialog.firstSkipped",
    defaultMessage: "First payment to skip",
    description: "Field",
  },
  skipCount: {
    id: "finance.schedule.dialog.skipCount",
    defaultMessage: "Payments to skip",
    description: "Field",
  },
  holidayHint: {
    id: "finance.schedule.dialog.holidayHint",
    defaultMessage:
      "Interest still accrues and is added to the balance; the payments after the holiday are recalculated so the loan ends on the same date.",
    description: "Hint of the payment holiday dialog",
  },
  reason: {
    id: "finance.schedule.dialog.reason",
    defaultMessage: "Reason",
    description: "Field: why (kept in the version history)",
  },
  reasonHint: {
    id: "finance.schedule.dialog.reasonHint",
    defaultMessage: "Kept in the schedule's version history, e.g. the lender's notice.",
    description: "Hint under the reason",
  },
  reasonRequired: {
    id: "finance.schedule.dialog.reasonRequired",
    defaultMessage: "Say why the schedule changes.",
    description: "Error when saving without a reason",
  },
  previewing: {
    id: "finance.schedule.dialog.previewing",
    defaultMessage: "Working out the new schedule…",
    description: "Live region while the preview loads",
  },
  fillIn: {
    id: "finance.schedule.dialog.fillIn",
    defaultMessage: "Fill in the change to see what it does to the schedule.",
    description: "Placeholder of the diff before the form is complete",
  },
  effect: {
    id: "finance.schedule.dialog.effect",
    defaultMessage: "Before and after",
    description: "Heading of the totals delta",
  },
  totalsPayment: {
    id: "finance.schedule.dialog.totalsPayment",
    defaultMessage: "Payments",
    description: "Row: number of payments before → after",
  },
  totalsInterest: {
    id: "finance.schedule.dialog.totalsInterest",
    defaultMessage: "Total interest",
    description: "Row",
  },
  totalsPayoff: {
    id: "finance.schedule.dialog.totalsPayoff",
    defaultMessage: "Payoff date",
    description: "Row",
  },
  colBefore: {
    id: "finance.schedule.dialog.colBefore",
    defaultMessage: "Before",
    description: "Column",
  },
  colAfter: {
    id: "finance.schedule.dialog.colAfter",
    defaultMessage: "After",
    description: "Column",
  },
  colDifference: {
    id: "finance.schedule.dialog.colDifference",
    defaultMessage: "Difference",
    description: "Column",
  },
  colWhat: { id: "finance.schedule.dialog.colWhat", defaultMessage: "What", description: "Column" },
  payoffDays: {
    id: "finance.schedule.dialog.payoffDays",
    defaultMessage: "{days, plural, =0 {same day} one {# day later} other {# days later}}",
    description: "How far the payoff date moved (positive: later)",
  },
  payoffSooner: {
    id: "finance.schedule.dialog.payoffSooner",
    defaultMessage: "{days, plural, one {# day sooner} other {# days sooner}}",
    description: "How far the payoff date moved (sooner)",
  },
  interestSaved: {
    id: "finance.schedule.dialog.interestSaved",
    defaultMessage: "Interest saved {amount}",
    description: "Effect line of an extra payment",
  },
  interestAdded: {
    id: "finance.schedule.dialog.interestAdded",
    defaultMessage: "Interest added {amount}",
    description: "Effect line when the change costs more interest",
  },
  kept: {
    id: "finance.schedule.dialog.kept",
    defaultMessage:
      "{count, plural, =0 {Every payment is recalculated from payment {from}.} one {Payment 1 stays unchanged; payments from {from} are recalculated.} other {Payments 1 to # stay unchanged; payments from {from} are recalculated.}}",
    description:
      "Which payments are kept (posted, before the change) and from which one it changes",
  },
  changedRows: {
    id: "finance.schedule.dialog.changedRows",
    defaultMessage: "Changed payments",
    description: "Accessible name of the diff table",
  },
  colNumber: {
    id: "finance.schedule.dialog.colNumber",
    defaultMessage: "#",
    description: "Column",
  },
  colDate: { id: "finance.schedule.dialog.colDate", defaultMessage: "Date", description: "Column" },
  colPayment: {
    id: "finance.schedule.dialog.colPayment",
    defaultMessage: "Payment",
    description: "Column: before → after",
  },
  colInterest: {
    id: "finance.schedule.dialog.colInterest",
    defaultMessage: "Interest",
    description: "Column: before → after",
  },
  colChange: {
    id: "finance.schedule.dialog.colChange",
    defaultMessage: "Change",
    description: "Column",
  },
  beforeAfter: {
    id: "finance.schedule.dialog.beforeAfter",
    defaultMessage: "{before} → {after}",
    description: "A value before and after the change",
  },
  changeKind: {
    id: "finance.schedule.dialog.changeKind",
    defaultMessage:
      "{kind, select, changed {Changed} added {Added} removed {No longer needed} other {Changed}}",
    description: "What happens to a payment (text, not colour alone)",
  },
  moreChanges: {
    id: "finance.schedule.dialog.moreChanges",
    defaultMessage: "{count, plural, one {# more payment changes} other {# more payments change}}",
    description: "Under a collapsed diff",
  },
  none: {
    id: "finance.schedule.dialog.none",
    defaultMessage: "—",
    description: "No value (e.g. no payoff date to compare)",
  },
  saved: {
    id: "finance.schedule.dialog.saved",
    defaultMessage: "Schedule version {version} saved.",
    description: "Live region after saving",
  },
});
