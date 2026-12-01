import { defineMessages } from "@/i18n";

/** The dashboard tile "Loan payments" (FN-03-T17, wireframe FN-03.3 marker 2). */
export const wm = defineMessages({
  dueWeek: {
    id: "finance.loanWidget.dueWeek",
    defaultMessage: "{count} due this week · {amount}",
    description: "Loan payments due in the next 7 days: count and total",
  },
  overdue: {
    id: "finance.loanWidget.overdue",
    defaultMessage: "{count} overdue · {amount}",
    description: "Overdue loan payments: count and total",
  },
  item: {
    id: "finance.loanWidget.item",
    defaultMessage: "{loan} · payment {n} · {date} · {amount}",
    description: "One loan payment in the tile's list",
  },
  empty: {
    id: "finance.loanWidget.empty",
    defaultMessage: "No loan payments due this week and none overdue.",
    description: "The tile's 0 state",
  },
  openLoans: {
    id: "finance.loanWidget.openLoans",
    defaultMessage: "Open loans",
    description: "Link to the loans list",
  },
  dueList: {
    id: "finance.loanWidget.dueList",
    defaultMessage: "Due this week",
    description: "Accessible name of the list of payments due this week",
  },
  overdueList: {
    id: "finance.loanWidget.overdueList",
    defaultMessage: "Overdue",
    description: "Accessible name of the list of overdue payments",
  },
});
