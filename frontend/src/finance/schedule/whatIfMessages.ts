import { defineMessages } from "@/i18n";

/** "What if I pay extra?" slider (FN-02-T18, EXTRA X7). */
export const wm = defineMessages({
  title: {
    id: "finance.schedule.whatIf.title",
    defaultMessage: "What if I pay extra?",
    description: "Heading of the what-if card",
  },
  intro: {
    id: "finance.schedule.whatIf.intro",
    defaultMessage: "Try an extra amount with every payment. Nothing is saved while you try.",
    description: "Intro of the what-if card",
  },
  slider: {
    id: "finance.schedule.whatIf.slider",
    defaultMessage: "Extra with every payment",
    description: "Label of the slider and the amount field",
  },
  amount: {
    id: "finance.schedule.whatIf.amount",
    defaultMessage: "Extra amount",
    description: "Label of the typed amount",
  },
  keys: {
    id: "finance.schedule.whatIf.keys",
    defaultMessage: "Arrow keys ±$10, Page Up / Page Down ±$100.",
    description: "Keyboard hint of the slider",
  },
  saved: {
    id: "finance.schedule.whatIf.saved",
    defaultMessage: "Interest saved",
    description: "Result label",
  },
  payoff: {
    id: "finance.schedule.whatIf.payoff",
    defaultMessage: "New payoff date",
    description: "Result label",
  },
  payoffDetail: {
    id: "finance.schedule.whatIf.payoffDetail",
    defaultMessage:
      "{count, plural, =0 {Same number of payments} one {# payment sooner} other {# payments sooner}} (was {before})",
    description: "Under the new payoff date",
  },
  outflow: {
    id: "finance.schedule.whatIf.outflow",
    defaultMessage: "New payment",
    description: "Result label: the regular payment plus the extra",
  },
  paysOff: {
    id: "finance.schedule.whatIf.paysOff",
    defaultMessage: "This pays the loan off with the next payment.",
    description: "State: the extra covers the whole balance",
  },
  startsAt: {
    id: "finance.schedule.whatIf.startsAt",
    defaultMessage: "The extra starts with payment {n}; posted payments don't change.",
    description: "State: a loan with payments already made",
  },
  approximate: {
    id: "finance.schedule.whatIf.approximate",
    defaultMessage:
      "Approximate: later changes on this loan are confirmed when you make it a plan.",
    description: "State: the browser's preview can't include recorded future changes",
  },
  reset: { id: "finance.schedule.whatIf.reset", defaultMessage: "Reset", description: "Button" },
  plan: {
    id: "finance.schedule.whatIf.plan",
    defaultMessage: "Make it a plan",
    description: "Button: opens the extra-payment dialog pre-filled",
  },
  loading: {
    id: "finance.schedule.whatIf.loading",
    defaultMessage: "Loading the what-if…",
    description: "Live region while loading",
  },
});
