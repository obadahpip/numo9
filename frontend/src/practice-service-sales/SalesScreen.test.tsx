import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { Sale } from "./api";
import { SalesScreen } from "./SalesScreen";

/** P-03-T10 — the practice's service sales: rows equal the records, links, status filter; axe. */
afterEach(() => vi.unstubAllGlobals());

const paid: Sale = {
  id: "s-1",
  created_at: "2026-12-03T15:00:00Z",
  organisation: { id: "o-1", name: "Maple & Pine Supply Co." },
  service: { id: "v-1", name: "T2 year-end package" },
  total: "2090.50",
  currency: "CAD",
  status: "fulfilled",
  status_label: "Paid",
  failure_message: "",
  invoice: { number: "INV-0042", href: "/o/books/sales/invoices/i-1" },
  engagement: { number: "ENG-0012", href: "/p/firm/engagements/e-1" },
  bill: { outcome: "recorded", number: "BILL-0007", href: "/o/o-1/purchases/bills/b-1" },
};
const expired: Sale = {
  ...paid,
  id: "s-2",
  service: { id: "v-2", name: "Monthly bookkeeping" },
  total: "395.50",
  status: "expired",
  status_label: "Checkout expired",
  invoice: null,
  engagement: null,
  bill: { outcome: "", number: "", href: null },
};

it("lists the sales with their links and filters by status", async () => {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        const only = url.includes("status=expired");
        const sales = only ? [expired] : [paid, expired];
        return {
          body: { practice: { id: "firm", name: "Lakeview CPA" }, count: sales.length, sales },
        };
      }),
    ),
  );
  const { container } = renderWithIntl(<SalesScreen practice="firm" />);
  const row = await screen.findByText("T2 year-end package");
  const cells = within(row.closest("tr")!);
  expect(cells.getByText("$2,090.50")).toBeInTheDocument();
  expect(cells.getByRole("link", { name: "INV-0042" })).toHaveAttribute(
    "href",
    "/o/books/sales/invoices/i-1",
  );
  expect(cells.getByRole("link", { name: "ENG-0012" })).toHaveAttribute(
    "href",
    "/p/firm/engagements/e-1",
  );
  expect(cells.getByRole("link", { name: "BILL-0007" })).toHaveAttribute(
    "href",
    "/o/o-1/purchases/bills/b-1",
  );
  expect(screen.getAllByRole("row")).toHaveLength(3);
  await expectNoAxeViolations(container);
  await userEvent.selectOptions(screen.getByLabelText("Status"), "expired");
  await waitFor(() => expect(screen.getAllByRole("row")).toHaveLength(2));
  expect(urls.at(-1)).toBe("/api/v1/practice/service-sales?practice=firm&status=expired");
  expect(screen.queryByText("T2 year-end package")).not.toBeInTheDocument();
});
