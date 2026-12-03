import { defineMessages } from "@/i18n";

/**
 * The payment term's plain-language summary sentence (FN-04-T03, wireframe FN-04.1 marker 5):
 * one message per piece, joined by `termsSummary`. Pieces start in lower case; the sentence's
 * first letter is capitalised in code (English and French both allow it).
 */
export const sm = defineMessages({
  discount: {
    id: "finance.creditTerms.summary.discount",
    defaultMessage: "{pct, number} % off if paid within {days, plural, one {# day} other {# days}}",
    description: "Early-payment discount piece, e.g. 2 % off if paid within 10 days",
  },
  otherwise: {
    id: "finance.creditTerms.summary.otherwise",
    defaultMessage: "{discount}, otherwise {due}",
    description: "Discount piece followed by the due-date piece",
  },
  dueOnReceipt: {
    id: "finance.creditTerms.summary.dueOnReceipt",
    defaultMessage: "due on receipt",
    description: "Due-date piece: 0 days after the document date",
  },
  dueInDays: {
    id: "finance.creditTerms.summary.dueInDays",
    defaultMessage: "due in {days, plural, one {# day} other {# days}}",
    description: "Due-date piece: n days after the document date",
  },
  dueEndOfMonth: {
    id: "finance.creditTerms.summary.dueEndOfMonth",
    defaultMessage: "due at the end of the month",
    description: "Due-date piece: 0 days after the end of the document month",
  },
  dueAfterMonthEnd: {
    id: "finance.creditTerms.summary.dueAfterMonthEnd",
    defaultMessage: "due {days, plural, one {# day} other {# days}} after the end of the month",
    description: "Due-date piece: n days after the end of the document month",
  },
  dueFollowingMonth: {
    id: "finance.creditTerms.summary.dueFollowingMonth",
    defaultMessage:
      "due on the {day, selectordinal, one {#st} two {#nd} few {#rd} other {#th}} of the following month",
    description: "Due-date piece: the nth of the month after the document's",
  },
  dueCurrentMonth: {
    id: "finance.creditTerms.summary.dueCurrentMonth",
    defaultMessage:
      "due on the {day, selectordinal, one {#st} two {#nd} few {#rd} other {#th}} of the month",
    description: "Due-date piece: the nth of the document's month",
  },
  interest: {
    id: "finance.creditTerms.summary.interest",
    defaultMessage: "{rate, number} % per {period, select, month {month} other {year}} interest",
    description: "Late-interest piece: rate and period, e.g. 1.5 % per month interest",
  },
  compounded: {
    id: "finance.creditTerms.summary.compounded",
    defaultMessage: "{interest}, compounded",
    description: "Late-interest piece when the interest is compound",
  },
  grace: {
    id: "finance.creditTerms.summary.grace",
    defaultMessage: "{interest} after {days, plural, one {# day''s} other {# days''}} grace",
    description: "Late-interest piece with a grace period after the due date",
  },
  minimum: {
    id: "finance.creditTerms.summary.minimum",
    defaultMessage: "{interest}, minimum {amount}",
    description: "Late-interest piece with a minimum charge (amount already formatted)",
  },
  join: {
    id: "finance.creditTerms.summary.join",
    defaultMessage: "{first}; {second}",
    description: "Joins the due-date piece and the late-interest piece",
  },
});
