import { defineMessages } from "@/i18n";

/** Budget vs actual in the report runner (K-04-T07). */
export const bvm = defineMessages({
  budget: { id: "reports.budgets.budget", defaultMessage: "Budget", description: "Param label" },
  defaultBudget: {
    id: "reports.budgets.defaultBudget",
    defaultMessage: "The approved budget of the year",
    description: "Option: let the report choose the approved budget",
  },
  budgetOption: {
    id: "reports.budgets.budgetOption",
    defaultMessage: "{name} · {status}",
    description: "A budget in the picker with its status",
  },
  project: {
    id: "reports.budgets.project",
    defaultMessage: "Project",
    description: "Param label: one project's budget and actuals",
  },
  projectHint: {
    id: "reports.budgets.projectHint",
    defaultMessage: "All projects",
    description: "Placeholder of the project field",
  },
  byProject: {
    id: "reports.budgets.byProject",
    defaultMessage: "Rows by project",
    description: "Switch: one row per account and project",
  },
  rule: {
    id: "reports.budgets.rule",
    defaultMessage:
      "Variance = actual − budget. Revenue above budget and expenses below budget are favourable; the word is always shown, the colour only repeats it.",
    description: "The variance rule under the table",
  },
  // ---- budget lines drawer ----
  linesTitle: {
    id: "reports.budgets.linesTitle",
    defaultMessage: "Budget lines · {account}",
    description: "Title of the budget lines drawer",
  },
  linesSummary: {
    id: "reports.budgets.linesSummary",
    defaultMessage: "{budget} · {count, plural, one {# line} other {# lines}} · total {total}",
    description: "Summary of the budget lines drawer",
  },
  month: { id: "reports.budgets.month", defaultMessage: "Month", description: "Column" },
  amount: { id: "reports.budgets.amount", defaultMessage: "Amount", description: "Column" },
  noProject: {
    id: "reports.budgets.noProject",
    defaultMessage: "All projects",
    description: "A budget line without a project",
  },
  openGrid: {
    id: "reports.budgets.openGrid",
    defaultMessage: "Open the budget grid",
    description: "Link from the drawer to the budget grid",
  },
  close: { id: "reports.budgets.close", defaultMessage: "Close", description: "Drawer close" },
  failed: {
    id: "reports.budgets.failed",
    defaultMessage: "The budget lines couldn't be loaded.",
    description: "Error",
  },
  retry: { id: "reports.budgets.retry", defaultMessage: "Try again", description: "Button" },
});
