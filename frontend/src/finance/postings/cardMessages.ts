import { defineMessages } from "@/i18n";

/** The "Looks like a loan payment" suggestion card (FN-03-T15, wireframe FN-03.2). */
export const cm = defineMessages({
  title: {
    id: "finance.loanCard.title",
    defaultMessage: "Looks like a payment on {loan} (#{n} of {count})",
    description: "Heading of the suggestion card on a bank line",
  },
  due: {
    id: "finance.loanCard.due",
    defaultMessage:
      "Due {date} · {payment} · {days, plural, =0 {the line is on the due date} one {the line is # day from the due date} other {the line is # days from the due date}}",
    description: "Under the card's heading",
  },
  evidence: {
    id: "finance.loanCard.evidence",
    defaultMessage: "Why it matches",
    description: "Accessible name of the evidence chips",
  },
  amountEqual: {
    id: "finance.loanCard.amountEqual",
    defaultMessage: "Amount equal",
    description: "Evidence chip",
  },
  amountClose: {
    id: "finance.loanCard.amountClose",
    defaultMessage: "Amount close",
    description: "Evidence chip: within the tolerance",
  },
  dateClose: {
    id: "finance.loanCard.dateClose",
    defaultMessage:
      "{days, plural, =0 {On the due date} one {# day from the due date} other {# days from the due date}}",
    description: "Evidence chip",
  },
  payee: {
    id: "finance.loanCard.payee",
    defaultMessage: "Payee is the lender",
    description: "Evidence chip",
  },
  reference: {
    id: "finance.loanCard.reference",
    defaultMessage: "Reference {reference}",
    description: "Evidence chip",
  },
  willPost: {
    id: "finance.loanCard.willPost",
    defaultMessage: "It will post",
    description: "Heading of the split preview",
  },
  account: { id: "finance.loanCard.account", defaultMessage: "Account", description: "Column" },
  debit: { id: "finance.loanCard.debit", defaultMessage: "Debit", description: "Column" },
  credit: { id: "finance.loanCard.credit", defaultMessage: "Credit", description: "Column" },
  balanceAfter: {
    id: "finance.loanCard.balanceAfter",
    defaultMessage: "Balance after: {closing} = the schedule's closing balance after payment {n}",
    description: "Under the split preview",
  },
  lateFee: {
    id: "finance.loanCard.lateFee",
    defaultMessage: "Includes the late fee of {fee} (overdue payment).",
    description: "Under the split preview when the payment is overdue with a late fee",
  },
  differs: {
    id: "finance.loanCard.differs",
    defaultMessage:
      "{amount} — {gap} {more, select, true {more} other {less}} than payment {n} ({payment})",
    description: "Heading of the difference prompt",
  },
  where: {
    id: "finance.loanCard.where",
    defaultMessage: "Where does the {gap} go? Nothing posts until you choose.",
    description: "Difference prompt",
  },
  choice: {
    id: "finance.loanCard.choice",
    defaultMessage:
      "{choice, select, extra {Extra principal — a new schedule version (extra payment), the payoff moves earlier} fee {Loan fee — interest and bank charges} variance {Variance — an account you choose} other {Other}}",
    description: "Option of the difference prompt",
  },
  varianceAccount: {
    id: "finance.loanCard.varianceAccount",
    defaultMessage: "Variance account",
    description: "Account picker label",
  },
  chooseAccount: {
    id: "finance.loanCard.chooseAccount",
    defaultMessage: "Choose an account",
    description: "Account picker placeholder",
  },
  confirm: {
    id: "finance.loanCard.confirm",
    defaultMessage: "Confirm loan payment",
    description: "Button: post the split from this bank line",
  },
  dismiss: {
    id: "finance.loanCard.dismiss",
    defaultMessage: "Not a loan payment",
    description: "Button: hide the card for this line",
  },
  confirmed: {
    id: "finance.loanCard.confirmed",
    defaultMessage: "Payment {n} of {loan} posted as journal {label}.",
    description: "Live message after confirming",
  },
  failed: {
    id: "finance.loanCard.failed",
    defaultMessage: "The payment couldn't be posted.",
    description: "Generic refusal",
  },
  noBankLines: {
    id: "finance.loanCard.noBankLines",
    defaultMessage: "No open bank line looks like one of this loan's payments.",
    description: "Empty Postings tab section",
  },
  bankLines: {
    id: "finance.loanCard.bankLines",
    defaultMessage: "Bank lines that look like payments",
    description: "Postings tab section heading",
  },
});
