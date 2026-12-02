/** Budget vs actual fixtures (K-04-T07): the runner's catalogue entry and a run's body. */
import type { ReportBody, ReportSummary } from "../api";
import { BODY, summary } from "../fixtures";

export const BUDGET = "3f0e7c2a-91b4-4d8e-a6c5-1b2d3e4f5a60";

export const BVA: ReportSummary = summary({
  id: "budget_vs_actual",
  slug: "budget-vs-actual",
  name: "Budget vs actual",
  description: "Budget, actual and variance by account for a period.",
  feature: "accounting.budgets.read",
  params: [
    { name: "budget", kind: "text", default: null, choices: [], required: false },
    { name: "date_from", kind: "date", default: null, choices: [], required: true },
    { name: "date_to", kind: "date", default: null, choices: [], required: true },
    {
      name: "compare",
      kind: "choice",
      default: "none",
      choices: ["none", "previous", "prior_year"],
      required: false,
    },
    { name: "project", kind: "text", default: null, choices: [], required: false },
    { name: "by_project", kind: "bool", default: false, choices: [], required: false },
  ],
});

const period = { from: "2026-01-01", to: "2026-03-31" };
const drill = (account: string, assessment: string, label: string) => ({
  assessment,
  assessment_label: label,
  columns: [
    { kind: "budget", budget: BUDGET, account, project: "", ...period },
    { account, book: "accounting", project: "", ...period },
    null,
    null,
  ],
});

export const BVA_BODY: ReportBody = {
  ...BODY,
  report: "budget_vs_actual",
  params: { budget: BUDGET, date_from: "2026-01-01", date_to: "2026-03-31", compare: "none" },
  columns: [
    { key: "budget", label: "Budget" },
    { key: "actual", label: "Actual" },
    { key: "variance", label: "Variance" },
    { key: "variance_pct", label: "Variance %" },
  ],
  rows: [
    {
      key: "section:revenue",
      label: "Revenue",
      kind: "section",
      level: 0,
      values: [],
      drill: null,
    },
    {
      key: "account:4000",
      label: "4000 · Sales",
      kind: "row",
      level: 1,
      values: ["32000.00", "31500.00", "-500.00", "-1.60"],
      drill: drill("4000", "unfavourable", "Unfavourable") as never,
    },
    {
      key: "section:expense",
      label: "Expenses",
      kind: "section",
      level: 0,
      values: [],
      drill: null,
    },
    {
      key: "account:5100",
      label: "5100 · Job materials",
      kind: "row",
      level: 1,
      values: ["3000.00", "2750.00", "-250.00", "-8.30"],
      drill: drill("5100", "favourable", "Favourable") as never,
    },
    {
      key: "account:6100",
      label: "6100 · Rent",
      kind: "row",
      level: 1,
      values: ["7500.00", "7500.00", "0.00", "0.00"],
      drill: drill("6100", "on_budget", "On budget") as never,
    },
  ],
  totals: [
    {
      key: "net_income",
      label: "Net income",
      kind: "total",
      level: 0,
      values: ["21500.00", "20950.00", "-550.00", "-2.60"],
      drill: {
        assessment: "unfavourable",
        assessment_label: "Unfavourable",
        columns: [null, null, null, null],
      } as never,
    },
  ],
  header: { ...BODY.header, title: "Budget vs actual" },
};
