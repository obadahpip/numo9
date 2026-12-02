import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { CommitmentReport } from "./CommitmentReport";
import { COMMITMENTS, ORG, serveJson } from "./fixtures";

/**
 * E-01-T14 — commitment report: rows and total from the server, grouping and dates sent as the
 * query, the export links download that same query (export = screen; the file's rows and total
 * equal the JSON's in backend/tests/test_purchase_order_api.py).
 */
afterEach(() => vi.unstubAllGlobals());

function serve() {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        const by = new URL(url, "http://x").searchParams.get("by");
        return { body: { ...COMMITMENTS, by } };
      }),
    ),
  );
  return urls;
}

it("shows the open value per group with its total, and exports the same query", async () => {
  const urls = serve();
  renderWithIntl(<CommitmentReport org={ORG} />);
  expect(await screen.findByRole("row", { name: /Cedar Supply Co\./ })).toHaveTextContent(
    "Cedar Supply Co.12$570.00",
  );
  expect(screen.getByRole("row", { name: /Total/ })).toHaveTextContent("$770.00");
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Group by" }), "supplier");
  await userEvent.type(screen.getByLabelText("PO date from"), "2026-06-01");
  await waitFor(() =>
    expect(urls.at(-1)).toBe(`/api/v1/o/${ORG}/reports/commitments?by=supplier&from=2026-06-01`),
  );
  expect(await screen.findByRole("columnheader", { name: "Supplier" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/commitments?by=supplier&from=2026-06-01&export=csv`,
  );
  expect(screen.getByRole("link", { name: "Export Excel" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/commitments?by=supplier&from=2026-06-01&export=xlsx`,
  );
});

it("says when nothing is committed", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(serveJson(() => ({ body: { ...COMMITMENTS, rows: [], total: "0.00" } }))),
  );
  renderWithIntl(<CommitmentReport org={ORG} />);
  expect(await screen.findByText("Nothing is committed for these dates.")).toBeVisible();
});

it("grouped by account, shows the remaining budget of the approved budget (K-04-T08)", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson(() => ({
        body: {
          ...COMMITMENTS,
          by: "account",
          rows: [
            {
              key: "a1",
              label: "5000 · Purchases",
              amount: "250.00",
              lines: 1,
              orders: 1,
              budget: "12000.00",
              spent: "2000.00",
              remaining: "9750.00",
            },
            {
              key: "a2",
              label: "5100 · Freight",
              amount: "400.00",
              lines: 1,
              orders: 1,
              budget: "0.00",
              spent: "0.00",
              remaining: "-400.00",
            },
          ],
          total: "650.00",
          budget: {
            id: "b",
            name: "FY2026 operating",
            fiscal_year: 2026,
            version: "original",
            url: "/x",
          },
        },
      })),
    ),
  );
  renderWithIntl(<CommitmentReport org={ORG} />);
  expect(await screen.findByRole("columnheader", { name: "Remaining budget" })).toBeVisible();
  expect(screen.getByRole("row", { name: /5000 · Purchases/ })).toHaveTextContent(
    "$12,000.00$2,000.00$9,750.00",
  );
  expect(screen.getByRole("row", { name: /5100 · Freight/ })).toHaveTextContent(
    "$400.00 over budget",
  );
  expect(screen.getByText(/Budget: FY2026 operating \(FY2026\)/)).toBeVisible();
});
