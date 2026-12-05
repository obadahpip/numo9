import { defineMessages } from "@/i18n";

/** The bill's "pay now or later" banner and the invoice's interest chip (FN-04-T14). */
export const bm = defineMessages({
  title: {
    id: "finance.creditTerms.banner.title",
    defaultMessage: "Pay now or later?",
    description:
      "Heading of the bill banner comparing paying early with the discount and paying on the due date",
  },
  terms: {
    id: "finance.creditTerms.banner.terms",
    defaultMessage:
      "{pct} % off if paid within {days, plural, one {# day} other {# days}}, otherwise due in {net, plural, one {# day} other {# days}}.",
    description: "The bill's discount terms in one sentence",
  },
  payBy: {
    id: "finance.creditTerms.banner.payBy",
    defaultMessage: "Pay by {date, date, full}",
    description: "Choice 1 heading: pay by the last day of the discount window",
  },
  payByDetail: {
    id: "finance.creditTerms.banner.payByDetail",
    defaultMessage: "Pay {amount} · save {saving} ({pct} %)",
    description: "Choice 1 detail: amount to pay and the discount saved",
  },
  payLater: {
    id: "finance.creditTerms.banner.payLater",
    defaultMessage: "Pay on the due date {date, date, full}",
    description: "Choice 2 heading: pay the full amount on the due date",
  },
  payLaterDetail: {
    id: "finance.creditTerms.banner.payLaterDetail",
    defaultMessage: "Pay {amount} · {days, plural, one {# more day} other {# more days}} of credit",
    description: "Choice 2 detail: full amount and the days of credit gained",
  },
  cost: {
    id: "finance.creditTerms.banner.cost",
    defaultMessage: "Cost of waiting: {pct} % a year",
    description: "Effective annual cost of not taking the discount",
  },
  formula: {
    id: "finance.creditTerms.banner.formula",
    defaultMessage: "(d ÷ (1 − d)) × (365 ÷ ({net} − {days})) · {source}",
    description: "The formula behind the cost with the bill's days, and whose formula it is",
  },
  defaultFormula: {
    id: "finance.creditTerms.banner.defaultFormula",
    defaultMessage: "Numo9 default formula",
    description: "The cost uses Numo9's default formula (not yet replaced by the client's)",
  },
  clientFormula: {
    id: "finance.creditTerms.banner.clientFormula",
    defaultMessage: "formula version {version}",
    description: "The cost uses an approved replacement formula (its version)",
  },
  daysLeft: {
    id: "finance.creditTerms.banner.daysLeft",
    defaultMessage: "{days, plural, =0 {Last day} one {# day left} other {# days left}}",
    description: "Days left in the discount window",
  },
  payNow: {
    id: "finance.creditTerms.banner.payNow",
    defaultMessage: "Pay {amount} now",
    description: "Action: open a payment with the discount",
  },
  schedule: {
    id: "finance.creditTerms.banner.schedule",
    defaultMessage: "Schedule for {date, date, medium}",
    description: "Action: open a payment dated on the due date",
  },
  captured: {
    id: "finance.creditTerms.banner.captured",
    defaultMessage: "Discount captured — {amount} taken on {date, date, medium}",
    description: "Banner state: the discount was taken by a payment",
  },
  capturedNote: {
    id: "finance.creditTerms.banner.capturedNote",
    defaultMessage: "Posted once by the payment; this banner only reports it.",
    description: "Explanation under the captured state",
  },
  missed: {
    id: "finance.creditTerms.banner.missed",
    defaultMessage: "Discount window closed on {date, date, medium} — {amount} missed",
    description: "Banner state: the discount window passed without the discount",
  },
  missedNote: {
    id: "finance.creditTerms.banner.missedNote",
    defaultMessage: "Counted in Discounts missed; the full {amount} is due.",
    description: "Explanation under the missed state",
  },
  interestChip: {
    id: "finance.creditTerms.banner.interestChip",
    defaultMessage: "Interest accrued: {amount}",
    description: "Invoice chip: late interest accrued and not yet charged",
  },
  interestDetail: {
    id: "finance.creditTerms.banner.interestDetail",
    defaultMessage:
      "{days, plural, one {# day} other {# days}} overdue on {balance} at {rate} % per {period, select, month {month} other {year}}; charged by the next interest run.",
    description: "Detail of the interest chip",
  },
});
