/** Budget fixtures for component tests and Playwright mocks (K-04). */
import type { Budget, Grid } from "./api";

export const ORG = "8c1d6f0e-2b0a-4a8e-9a43-6d1f0f2c7a11";
export const BUDGET_ID = "3f0e7c2a-91b4-4d8e-a6c5-1b2d3e4f5a60";

export const MONTHS = Array.from(
  { length: 12 },
  (_, i) => `2026-${String(i + 1).padStart(2, "0")}-01`,
);

export function budget(fields: Partial<Budget> = {}): Budget {
  return {
    id: BUDGET_ID,
    name: "FY2026 operating",
    fiscal_year: 2026,
    version: "original",
    version_label: "Original",
    book: "accounting",
    book_label: "Accounting book",
    status: "draft",
    status_label: "Draft",
    editable: true,
    start_date: "2026-01-01",
    end_date: "2026-12-31",
    months: MONTHS,
    notes: "",
    total: "164602.00",
    url: `/o/${ORG}/accounting/budgets/${BUDGET_ID}`,
    updated_at: "2026-12-02T10:00:00Z",
    ...fields,
  };
}

const twelve = (amount: string) => Array.from({ length: 12 }, () => amount);

export function grid(fields: Partial<Budget> = {}): Grid {
  return {
    budget: budget(fields),
    months: MONTHS,
    rows: [
      {
        account: { id: "a-4000", code: "4000", name: "Sales", type: "revenue" },
        project: null,
        amounts: twelve("10000.00"),
        total: "120000.00",
      },
      {
        account: { id: "a-5100", code: "5100", name: "Job materials", type: "expense" },
        project: null,
        amounts: twelve("1000.00"),
        total: "12000.00",
      },
      {
        account: { id: "a-6100", code: "6100", name: "Rent", type: "expense" },
        project: { id: "p-1", code: "RENO-24", name: "Kitchen renovation" },
        amounts: twelve("0.00"),
        total: "0.00",
      },
    ],
    totals: {
      revenue: twelve("10000.00"),
      expenses: twelve("1000.00"),
      net: twelve("9000.00"),
      revenue_total: "120000.00",
      expenses_total: "12000.00",
      net_total: "108000.00",
    },
  };
}
