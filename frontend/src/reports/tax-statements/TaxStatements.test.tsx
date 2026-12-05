import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { GATED } from "@/sales/credit-notes/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { ORG, YEAR, balanceSheet, draft, incomeStatement, stale } from "./fixtures";
import { TaxStatements } from "./TaxStatements";

/**
 * K-08-T12 — the tax statements screens: tax view and side by side (view in the request and the
 * URL), expandable explanation rows with their journals, the income-tax popover with its link to
 * G-08, the banners (out of date, draft), the balance sheet's UCC reconciliation and loss
 * carry-forward, 402.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(handler: (url: URL) => { status?: number; body: unknown }) {
  const calls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        calls.push(url);
        return handler(url);
      }),
    ),
  );
  return calls;
}

function byView(url: URL) {
  const side = url.searchParams.get("view") === "side_by_side";
  const balance = url.pathname.endsWith("/bs");
  return {
    body: balance
      ? balanceSheet(side ? "side_by_side" : "tax")
      : incomeStatement(side ? "side_by_side" : "tax"),
  };
}

it("shows the tax income statement with the income-tax line and its popover", async () => {
  const calls = serve(byView);
  const { container } = renderWithIntl(
    <TaxStatements org={ORG} kind="income-statement" year={YEAR} />,
  );
  expect(
    await screen.findByRole("heading", { level: 1, name: "Income statement for tax purposes" }),
  ).toBeInTheDocument();
  expect(calls[0]?.pathname).toBe(`/api/v1/o/${ORG}/reports/tax-statements/is`);
  expect(calls[0]?.searchParams.get("tax_year")).toBe("2026");
  expect(calls[0]?.searchParams.get("view")).toBe("tax");
  expect(screen.getByText("Tax book")).toBeInTheDocument();
  expect(screen.getByTestId("row-net_income_for_tax")).toHaveTextContent("$178,500.00");
  expect(screen.getByTestId("row-income_tax")).toHaveTextContent("$19,883.01");
  expect(screen.getByTestId("row-net_income_after_tax")).toHaveTextContent("$158,616.99");
  expect(screen.getByText(/Income tax confirmed by A. Nguyen/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Export PDF" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/tax-statements/is/export?tax_year=2026&view=tax&file=pdf`,
  );
  expect(screen.getByRole("link", { name: "Export XLSX" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/tax-statements/is/export?tax_year=2026&view=tax&file=xlsx`,
  );
  await userEvent.click(screen.getByRole("button", { name: "How the income tax was computed" }));
  const popover = screen.getByTestId("tax-popover");
  expect(within(popover).getByText("Confirmed · version 1")).toBeInTheDocument();
  expect(within(popover).getByText("Taxable income").nextSibling).toHaveTextContent("$170,000.00");
  expect(within(popover).getByText("Non-capital losses applied").nextSibling).toHaveTextContent(
    "($8,500.00)",
  );
  expect(within(popover).getByText("Federal — small business 9 %")).toBeInTheDocument();
  expect(within(popover).getByText("ON (100.00 % of income)").nextSibling).toHaveTextContent(
    "$4,583.01",
  );
  expect(within(popover).getByText(/Balance owing · due/).nextSibling).toHaveTextContent(
    "$1,883.01",
  );
  expect(
    within(popover).getByRole("link", { name: "Open the corporate tax computation" }),
  ).toHaveAttribute("href", `/o/${ORG}/tax/corporate/2026`);
  await expectNoAxeViolations(container);
});

it("switches to side by side with expandable explanation rows", async () => {
  const replace = vi.spyOn(window.history, "replaceState");
  const calls = serve(byView);
  renderWithIntl(<TaxStatements org={ORG} kind="income-statement" year={YEAR} />);
  await screen.findByTestId("row-net_income_for_tax");
  await userEvent.click(screen.getByRole("button", { name: "Side by side" }));
  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Income statement for tax purposes — side by side",
    }),
  ).toBeInTheDocument();
  expect(calls.at(-1)?.searchParams.get("view")).toBe("side_by_side");
  expect(replace).toHaveBeenLastCalledWith(
    null,
    "",
    `/o/${ORG}/reports/tax-statements/income-statement/2026?view=side_by_side`,
  );
  const table = await screen.findByTestId("tax-statement");
  for (const name of ["Accounting", "Adjustments", "Tax"]) {
    expect(within(table).getByRole("columnheader", { name })).toBeInTheDocument();
  }
  const meals = screen.getByTestId("row-account:6010");
  expect(meals).toHaveTextContent("$3,000.00");
  expect(meals).toHaveTextContent("($1,500.00)");
  expect(meals).toHaveTextContent("$1,500.00");
  const open = within(meals).getByRole("button", { name: /Why 6010 · Meals/ });
  expect(open).toHaveAttribute("aria-expanded", "false");
  await userEvent.click(open);
  expect(open).toHaveAttribute("aria-expanded", "true");
  const explained = screen.getByTestId("explain-account:6010-meals_entertainment");
  expect(explained).toHaveTextContent("Meals and entertainment (50 %) · line 121");
  expect(explained).toHaveTextContent("Only half of meals and entertainment is deductible");
  expect(within(explained).getByRole("link", { name: /Journal/ })).toHaveAttribute(
    "href",
    expect.stringMatching(new RegExp(`^/o/${ORG}/accounting/journals/`)),
  );
  await userEvent.click(
    within(screen.getByTestId("row-account:6500")).getByRole("button", { name: /Why/ }),
  );
  expect(screen.getByTestId("explain-account:6500-amortization")).toHaveTextContent(
    "tax uses capital cost allowance (CCA) instead",
  );
  expect(screen.getByTestId("row-income_tax")).toHaveTextContent("$0.00");
  expect(
    screen.getByText("Every line reconciles: accounting + adjustments = tax."),
  ).toBeInTheDocument();
});

it("shows the out-of-date and draft banners with their links", async () => {
  serve(() => ({ body: draft(stale()) }));
  renderWithIntl(<TaxStatements org={ORG} kind="income-statement" year={YEAR} />);
  const banner = await screen.findByTestId("banner-tax_statements.stale");
  expect(banner).toHaveAttribute("role", "alert");
  expect(banner).toHaveTextContent("Out of date — entries were posted after");
  expect(within(banner).getByRole("link", { name: "Recompute in Corporate tax" })).toHaveAttribute(
    "href",
    `/o/${ORG}/tax/corporate/2026`,
  );
  expect(screen.getByTestId("banner-tax_statements.draft_estimate")).toHaveTextContent(
    "Draft estimate",
  );
  expect(screen.getByTestId("row-income_tax")).toHaveTextContent("Income tax — draft estimate");
  await userEvent.click(screen.getByRole("button", { name: "How the income tax was computed" }));
  expect(screen.getByText("Draft estimate · version 1")).toBeInTheDocument();
});

it("links the no-CCA-claim warning to the CCA schedule", async () => {
  const body = incomeStatement();
  body.alerts = [
    {
      code: "tax_statements.no_cca_claim",
      level: "warning",
      message: "No CCA claimed for 2026 yet — amortization is added back and CCA is 0.00.",
    },
  ];
  serve(() => ({ body }));
  renderWithIntl(<TaxStatements org={ORG} kind="income-statement" year={YEAR} />);
  const notice = await screen.findByTestId("banner-tax_statements.no_cca_claim");
  expect(notice).toHaveAttribute("role", "status");
  expect(within(notice).getByRole("link", { name: "Open the CCA schedule" })).toHaveAttribute(
    "href",
    `/o/${ORG}/tax/cca/2026`,
  );
});

it("shows the balance sheet with UCC, payable and the loss carry-forward", async () => {
  serve(byView);
  const { container } = renderWithIntl(
    <TaxStatements org={ORG} kind="balance-sheet" year={YEAR} />,
  );
  expect(
    await screen.findByRole("heading", { level: 1, name: "Balance sheet for tax purposes" }),
  ).toBeInTheDocument();
  expect(screen.getByTestId("row-current_tax_payable")).toHaveTextContent("$19,883.01");
  expect(screen.getByTestId("row-ucc:outside")).toHaveTextContent("($15,000.00)");
  expect(screen.getByTestId("row-total:assets")).toHaveTextContent("$177,000.00");
  expect(screen.getByTestId("row-total:liabilities_and_equity")).toHaveTextContent("$177,000.00");
  const banner = screen.getByTestId("banner-tax_statements.ucc_difference");
  expect(within(banner).getByRole("link", { name: "Open the CCA schedule" })).toHaveAttribute(
    "href",
    `/o/${ORG}/tax/cca/2026`,
  );
  const ucc = screen.getByTestId("ucc-reconciliation");
  expect(within(ucc).getByText("= Tax-book carrying amount").nextSibling).toHaveTextContent(
    "($15,000.00)",
  );
  const losses = screen.getByTestId("loss-carry-forward");
  expect(within(losses).getByRole("rowheader", { name: "2024" })).toBeInTheDocument();
  expect(within(losses).getByText("2044")).toBeInTheDocument();
  expect(screen.getByTestId("loss-available")).toHaveTextContent("$0.00");
  expect(screen.getByRole("link", { name: "Income statement" })).toHaveAttribute(
    "href",
    `/o/${ORG}/reports/tax-statements/income-statement/2026`,
  );
  await expectNoAxeViolations(container);
});

it("shows the gated panel without the Tax product", async () => {
  serve(() => ({ status: 402, body: GATED }));
  const gated = renderWithIntl(<TaxStatements org={ORG} kind="income-statement" year={YEAR} />);
  expect(
    await within(gated.container).findByRole("heading", {
      level: 1,
      name: /isn't in this organisation's package/,
    }),
  ).toBeInTheDocument();
  expect(screen.queryByTestId("tax-statement")).not.toBeInTheDocument();
});
