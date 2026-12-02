import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { CATALOGUE, ORG, serveJson } from "../fixtures";
import { ReportScreen } from "../ReportScreen";
import { BUDGET, BVA, BVA_BODY } from "./fixtures";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

/**
 * K-04-T07 — Budget vs actual in the runner: the budget parameters, the assessment as a word on
 * every row (not colour only), variance % as a percentage, the variance rule; figures drill to
 * lines — a budget figure to the budget lines, an actual figure to the ledger lines.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(urls: string[]) {
  const catalogue = {
    ...CATALOGUE,
    categories: [{ key: "financial", reports: [BVA] }],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.endsWith("/reports")) return { body: catalogue };
        if (url.includes("/budgets?") || url.endsWith("/budgets"))
          return { body: { results: [], count: 0 } };
        if (url.includes(`/budgets/${BUDGET}/lines`))
          return {
            body: {
              budget: { id: BUDGET, name: "FY2026 operating" },
              account: { id: "a", code: "4000", name: "Sales" },
              total: "32000.00",
              count: 2,
              lines: [
                { month: "2026-01-01", project: null, amount: "30000.00" },
                {
                  month: "2026-02-01",
                  project: { code: "RENO-24", name: "Reno" },
                  amount: "2000.00",
                },
              ],
              grid_url: `/o/${ORG}/accounting/budgets/${BUDGET}`,
            },
          };
        if (url.includes("/drill"))
          return {
            body: {
              account: { id: "a", code: "4000", name: "Sales" },
              total: "-31500.00",
              count: 0,
              page: 1,
              pages: 1,
              lines: [],
            },
          };
        return { body: BVA_BODY };
      }),
    ),
  );
}

it("labels every variance in words, prints variance % and states the rule", async () => {
  const urls: string[] = [];
  serve(urls);
  renderWithIntl(<ReportScreen org={ORG} slug="budget-vs-actual" />);
  const table = await screen.findByRole("table", { name: "Budget vs actual" });
  const sales = within(table).getByRole("rowheader", { name: /4000 · Sales/ });
  expect(sales).toHaveTextContent("Unfavourable");
  expect(within(table).getByRole("rowheader", { name: /5100/ })).toHaveTextContent("Favourable");
  expect(within(table).getByRole("rowheader", { name: /6100/ })).toHaveTextContent("On budget");
  expect(within(table).getByRole("rowheader", { name: /Net income/ })).toHaveTextContent(
    "Unfavourable",
  );
  expect(within(table).getByText("-1.6 %")).toBeInTheDocument();
  expect(screen.getByText(/Variance = actual − budget/)).toBeInTheDocument();
  expect(screen.getByRole("combobox", { name: "Budget" })).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Project" })).toBeInTheDocument();
});

it("a budget figure drills to the budget lines; an actual figure to the ledger lines", async () => {
  const urls: string[] = [];
  serve(urls);
  const user = userEvent.setup();
  renderWithIntl(<ReportScreen org={ORG} slug="budget-vs-actual" />);
  await screen.findByRole("table", { name: "Budget vs actual" });
  await user.click(screen.getByRole("button", { name: /4000 · Sales.*Budget$/ }));
  const drawer = await screen.findByRole("dialog");
  await waitFor(() => expect(within(drawer).getByText("$30,000.00")).toBeInTheDocument());
  expect(within(drawer).getByText("RENO-24")).toBeInTheDocument();
  expect(drawer).toHaveTextContent("total $32,000.00");
  expect(urls.some((u) => u.includes(`/budgets/${BUDGET}/lines?account=4000`))).toBe(true);
  await user.click(within(drawer).getByRole("button", { name: "Close" }));
  await user.click(screen.getByRole("button", { name: /4000 · Sales.*Actual$/ }));
  await waitFor(() =>
    expect(urls.some((u) => u.includes("/reports/budget-vs-actual/drill?account=4000"))).toBe(true),
  );
  expect(screen.queryByRole("button", { name: /4000 · Sales.*Variance$/ })).toBeNull();
});
