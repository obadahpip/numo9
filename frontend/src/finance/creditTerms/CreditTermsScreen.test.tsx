import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { CreditTermsScreen, quarterToDate } from "./CreditTermsScreen";
import { InterestRunScreen, lastMonthEnd } from "./InterestRunScreen";
import type { DiscountAnalytics, InterestAnalytics, RunPreview } from "./screenApi";

/**
 * FN-04-T15 — Credit terms & interest: the four tabs (tiles, table with total, GL tie-out, empty
 * state), grouping by supplier / customer / month, export links; the interest run preview
 * (customers and invoices, minimum noted, skipped with reasons, posting preview), create with the
 * preview's total, the stale refusal; axe clean.
 */
afterEach(() => vi.unstubAllGlobals());
const TODAY = new Date(2026, 11, 5);

const discounts: DiscountAnalytics = {
  side: "purchase",
  date_from: "2026-10-01",
  date_to: "2026-12-05",
  group_by: "contact",
  groups: [
    {
      key: "c1",
      label: "Northwind Lumber Ltd.",
      captured_count: 9,
      captured: "642.10",
      missed_count: 2,
      missed: "180.00",
      share: "78.1",
    },
    {
      key: "c2",
      label: "Algonquin Paints",
      captured_count: 0,
      captured: "0.00",
      missed_count: 3,
      missed: "190.70",
      share: "0.0",
    },
  ],
  captured: "642.10",
  captured_count: 9,
  missed: "370.70",
  missed_count: 5,
  share: "63.4",
  tieout: { gl_discount: "642.10", gl_tax_share: "0.00", difference: "0.00" },
};

const charged: InterestAnalytics = {
  kind: "charged",
  date_from: "2026-10-01",
  date_to: "2026-12-05",
  groups: [
    {
      key: "k1",
      label: "ON Customer Ltd",
      documents: 1,
      items: 2,
      amount: "27.19",
      non_deductible: "0.00",
    },
  ],
  total: "27.19",
  documents: 1,
  items: 2,
  non_deductible: "0.00",
  tieout: {
    accounts: [{ id: "a", code: "4500", name: "Interest income" }],
    gl: "30.00",
    difference: "-2.81",
  },
};

function serve(handler: (url: string, init?: RequestInit) => { status?: number; body: unknown }) {
  const seen: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.push(url);
        return handler(url, init);
      }),
    ),
  );
  return seen;
}

it("defaults the period to this quarter and the run to last month's end", () => {
  expect(quarterToDate(TODAY)).toEqual({ date_from: "2026-10-01", date_to: "2026-12-05" });
  expect(lastMonthEnd(TODAY)).toBe("2026-11-30");
});

it("shows the discount tabs, the interest tabs and the export links", async () => {
  const seen = serve((url) => {
    if (url.includes("/discounts/analytics")) return { body: discounts };
    if (url.includes("/terms-interest/charged")) return { body: charged };
    return { body: { ...charged, kind: "received", groups: [] } };
  });
  const { container } = renderWithIntl(<CreditTermsScreen org="acme" today={TODAY} />);
  const tiles = await screen.findByText("Captured share");
  expect(tiles.parentElement).toHaveTextContent("63.4 %");
  expect(seen[0]).toContain(
    "/finance/discounts/analytics?date_from=2026-10-01&date_to=2026-12-05&side=purchase&group_by=contact",
  );
  const table = screen.getByRole("table");
  expect(within(table).getByText("Northwind Lumber Ltd.")).toBeInTheDocument();
  expect(within(table).queryByText("Algonquin Paints")).not.toBeInTheDocument(); // nothing captured
  expect(container.querySelector("[data-total]")).toHaveTextContent("Total9$642.105$370.7063.4 %");
  expect(container.querySelector("[data-tieout=ok]")).toHaveTextContent("difference $0.00");
  expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    "/api/v1/o/acme/finance/credit-terms/export?date_from=2026-10-01&date_to=2026-12-05&tab=captured&export=csv&side=purchase&group_by=contact",
  );
  await expectNoAxeViolations(container);

  await userEvent.click(screen.getByRole("tab", { name: "Discounts missed" }));
  expect(await screen.findByText("Algonquin Paints")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("radio", { name: "Customer" }));
  await waitFor(() => expect(seen.at(-1)).toContain("side=sales&group_by=contact"));
  await userEvent.click(screen.getByRole("radio", { name: "Month" }));
  await waitFor(() => expect(seen.at(-1)).toContain("side=sales&group_by=month"));

  await userEvent.click(screen.getByRole("tab", { name: "Interest charged" }));
  expect(await screen.findByText("ON Customer Ltd")).toBeInTheDocument();
  expect(container.querySelector("[data-tieout=off]")).toHaveTextContent(
    "4500 Interest income in the GL $30.00 · difference -$2.81",
  );
  expect(screen.getByRole("link", { name: "Export XLSX" }).getAttribute("href")).toContain(
    "tab=charged&export=xlsx",
  );

  await userEvent.click(screen.getByRole("tab", { name: "Interest received" }));
  expect(
    await screen.findByText("No interest from Oct 1, 2026 to Dec 5, 2026."),
  ).toBeInTheDocument();
});

const preview: RunPreview = {
  as_at: "2026-11-30",
  account: { id: "a", code: "4500", name: "Interest income" },
  tax_code: "sales.exempt",
  total: "27.19",
  charges: [
    {
      contact: { id: "k1", name: "ON Customer Ltd" },
      currency: "CAD",
      total: "27.19",
      lines: [
        {
          invoice: { id: "i1", number: "INV-0042" },
          currency: "CAD",
          due_date: "2026-10-16",
          balance: "1000.00",
          terms: { rate_pct: "1.5", period: "month", method: "simple" },
          calculation: {
            start: "2026-10-16",
            end: "2026-11-30",
            days: 45,
            balance: "1000.00",
            amount: "22.19",
            minimum_applied: false,
          },
          amount: "22.19",
          skipped: null,
        },
        {
          invoice: { id: "i2", number: "INV-0050" },
          currency: "CAD",
          due_date: "2026-11-13",
          balance: "80.00",
          terms: { rate_pct: "1.5", period: "month", method: "simple" },
          calculation: {
            start: "2026-11-13",
            end: "2026-11-30",
            days: 17,
            balance: "80.00",
            amount: "5.00",
            minimum_applied: true,
          },
          amount: "5.00",
          skipped: null,
        },
      ],
    },
  ],
  skipped: [
    {
      invoice: { id: "i3", number: "INV-0051" },
      contact: { id: "k2", name: "QC Customer Inc" },
      currency: "CAD",
      due_date: "2026-10-16",
      balance: "3390.00",
      terms: null,
      calculation: null,
      amount: "0.00",
      skipped: "disputed",
    },
  ],
};

it("previews the run and creates the invoices with the preview's total", async () => {
  const posted: Record<string, unknown>[] = [];
  serve((url, init) => {
    if ((init?.method ?? "GET") === "GET") return { body: preview };
    posted.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
    if (posted.length === 1) {
      return { status: 409, body: { code: "finance.interest_run.stale", detail: "changed" } };
    }
    return {
      status: 201,
      body: {
        as_at: "2026-11-30",
        total: "27.19",
        invoices: [
          {
            id: "n1",
            number: "INV-0060",
            status: "approved",
            contact: "ON Customer Ltd",
            currency: "CAD",
            total: "27.19",
            url: "/o/acme/sales/invoices/n1",
          },
        ],
      },
    };
  });
  const { container } = renderWithIntl(<InterestRunScreen org="acme" today={TODAY} />);
  expect(screen.getByLabelText("Charge interest up to")).toHaveValue("2026-11-30");
  await userEvent.click(screen.getByRole("button", { name: "Preview" }));
  const table = await screen.findByRole("table", { name: "ON Customer Ltd (CAD) — $27.19" });
  expect(within(table).getByText("INV-0042")).toBeInTheDocument();
  expect(within(table).getByText("minimum charge")).toBeInTheDocument();
  expect(within(table).getAllByText("1.5 % per month")).toHaveLength(2);
  expect(container.querySelector("[data-skipped]")).toHaveTextContent(
    "INV-0051 · QC Customer Inc — Disputed",
  );
  expect(container.querySelector("[data-posting]")).toHaveTextContent(
    "Dr Accounts receivable $27.19 / Cr 4500 Interest income $27.19",
  );
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByLabelText("Create the invoices as drafts to review"));
  await userEvent.click(screen.getByRole("button", { name: "Create 1 interest invoice" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("preview again");
  await userEvent.click(screen.getByRole("button", { name: "Create 1 interest invoice" }));
  expect(await screen.findByRole("status")).toHaveTextContent(
    "1 interest invoice created, $27.19 in all.",
  );
  expect(screen.getByRole("link", { name: "INV-0060" })).toHaveAttribute(
    "href",
    "/o/acme/sales/invoices/n1",
  );
  expect(posted).toEqual([
    { as_at: "2026-11-30", expected_total: "27.19", drafts: true },
    { as_at: "2026-11-30", expected_total: "27.19", drafts: true },
  ]);
});
