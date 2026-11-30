import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { BODY, ORG, serveJson } from "../fixtures";
import type { BookReconciliation } from "./api";
import { BookReconciliationPanel } from "./BookReconciliationPanel";

/**
 * K-07-T19 — the Book Reconciliation screen: summary card (Accounting NI · Adjustments · Tax NI
 * · Difference 0.00 ✓), the Schedule 1 reconciliation and the drill-down to the journals.
 */
afterEach(() => vi.unstubAllGlobals());

export const RECONCILIATION: BookReconciliation = {
  date_from: "2026-01-01",
  date_to: "2026-12-31",
  reconciled: true,
  summary: {
    accounting_net_income: "25000.00",
    adjustments: "-1500.00",
    tax_net_income: "23500.00",
    difference: "0.00",
    reconciled: true,
  },
  accounts: [
    {
      account: { id: "a1", code: "6410", name: "Capital cost allowance", type: "expense" },
      section: "profit_and_loss",
      accounting: "0.00",
      accounting_only: "0.00",
      tax_only: "4500.00",
      tax: "4500.00",
      difference: "0.00",
      causes: [
        {
          entry: "e1",
          number: "J-0014",
          date: "2026-12-20",
          journal_type: "tax_adjustment",
          narration: "CCA claim 2026",
          book: "tax",
          amount: "4500.00",
          category: { key: "cca", name: "Capital cost allowance" },
        },
      ],
    },
  ],
  schedule1: {
    accounting_net_income: "25000.00",
    additions: [
      {
        key: "amortization",
        label: "Amortization add-back",
        schedule1_line: "104",
        amount: "3000.00",
      },
    ],
    total_additions: "3000.00",
    deductions: [
      { key: "cca", label: "Capital cost allowance", schedule1_line: "403", amount: "4500.00" },
    ],
    total_deductions: "4500.00",
    tax_net_income: "23500.00",
    difference: "0.00",
    reconciled: true,
  },
};

function serve(body: BookReconciliation) {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        return { body };
      }),
    ),
  );
  return urls;
}

const run = { ...BODY, params: { date_from: "2026-01-01", date_to: "2026-12-31" } };

it("summary card, Schedule 1 and the journals behind an account", async () => {
  const urls = serve(RECONCILIATION);
  renderWithIntl(<BookReconciliationPanel org={ORG} body={run} />);
  const card = await screen.findByRole("region", {
    name: "From accounting net income to tax net income",
  });
  expect(card).toHaveAttribute("data-summary", "reconciled");
  expect(within(card).getByText("$25,000.00")).toBeVisible();
  expect(within(card).getByText("$23,500.00")).toBeVisible();
  expect(within(card).getByText("$0.00 ✓")).toBeVisible();
  expect(
    within(card).getByText("The books reconcile: every difference is explained."),
  ).toBeVisible();
  expect(urls[0]).toBe(
    `/api/v1/o/${ORG}/reports/book-reconciliation?date_from=2026-01-01&date_to=2026-12-31`,
  );

  const schedule = screen.getByRole("region", { name: "Schedule 1 — net income for tax purposes" });
  expect(within(schedule).getByText("Amortization add-back (line 104)")).toBeVisible();
  expect(within(schedule).getByText("Capital cost allowance (line 403)")).toBeVisible();

  await userEvent.click(screen.getByText("6410 · Capital cost allowance"));
  const link = screen.getByRole("link", { name: "J-0014" });
  expect(link).toHaveAttribute("href", `/o/${ORG}/accounting/journals/e1`);
  expect(screen.getByText("Tax only")).toBeVisible();
});

it("a difference is a red card that says what isn't explained", async () => {
  serve({
    ...RECONCILIATION,
    reconciled: false,
    summary: { ...RECONCILIATION.summary, difference: "12.50", reconciled: false },
  });
  renderWithIntl(<BookReconciliationPanel org={ORG} body={run} />);
  const card = await screen.findByRole("region", {
    name: "From accounting net income to tax net income",
  });
  expect(card).toHaveAttribute("data-summary", "difference");
  expect(within(card).getByText(/\$12\.50 isn't explained/)).toBeVisible();
});
