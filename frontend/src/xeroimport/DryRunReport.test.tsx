import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Batch, DryRunReport as Report, ReportRow } from "./api";
import { DryRunReport } from "./DryRunReport";

/**
 * T-01-T30 — dry-run report: tiles, filters (the row query and the export links carry the same
 * filters: export = screen), a virtualised table rendering only the rows in view, rejects
 * disable Import with the reason.
 */
const REPORT = (reject: number): Report => ({
  ran_at: "2026-12-07T10:00:00Z",
  counts: { create: 171, update: 0, skip: 2, reject },
  by_type: [
    { name: "sales_invoices", counts: { create: 5, update: 0, skip: 1, reject }, planned: true },
  ],
  totals: {},
  projected_tb: { debit: "994.17", credit: "994.17", difference: "0.00" },
  can_import: reject === 0,
});
const ROWS: ReportRow[] = Array.from({ length: 5000 }, (_, n) => ({
  file: "sample_sales_invoices.csv",
  row: n + 2,
  export_type: "sales_invoices",
  record: `INV-${n}`,
  action: n === 4 ? "skip" : "create",
  reason: "",
}));

let report: Report | null;
let calls: string[];
beforeEach(() => {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.includes("/dry-run/rows")) return { body: { count: ROWS.length, results: ROWS } };
        if (init?.method === "POST") {
          report = REPORT(3);
          return { body: report };
        }
        return report ? { body: report } : { status: 404, body: {} };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

const BATCH = { id: "b1", stats: {} } as unknown as Batch;

it("runs the dry run: tiles, virtualised rows, rejects block Import", async () => {
  const user = userEvent.setup();
  report = null;
  renderWithIntl(<DryRunReport org="acme" batch={BATCH} />);
  await user.click(await screen.findByRole("button", { name: "Run the dry run" }));
  const tiles = await screen.findByRole("list", { name: "Dry run summary" });
  expect(within(tiles).getByText("Would create: 171")).toBeInTheDocument();
  expect(within(tiles).getByText("Trial balance difference: 0.00")).toBeInTheDocument();
  const region = await screen.findByRole("region", { name: "Dry run rows (5000)" });
  await waitFor(() => expect(within(region).getByText("INV-0")).toBeInTheDocument());
  expect(within(region).getAllByRole("row").length).toBeLessThan(60); // not 5,000
  expect(screen.getByRole("button", { name: "Import" })).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent("Import is blocked: 3 rows are rejected.");
});

it("filters drive both the rows and the export links; clean report enables Import", async () => {
  const user = userEvent.setup();
  report = REPORT(0);
  const onImport = vi.fn();
  renderWithIntl(<DryRunReport org="acme" batch={BATCH} onImport={onImport} />);
  await user.click(await screen.findByRole("button", { name: "Skipped" }));
  await user.selectOptions(screen.getByRole("combobox", { name: "Export type" }), "sales_invoices");
  await waitFor(() =>
    expect(
      calls.some((c) => c.includes("action=skip") && c.includes("export_type=sales_invoices")),
    ).toBe(true),
  );
  const csv = screen.getByRole("link", { name: "Export CSV" }).getAttribute("href") ?? "";
  expect(csv).toContain("file_type=csv");
  expect(csv).toContain("action=skip");
  expect(csv).toContain("export_type=sales_invoices");
  await user.click(screen.getByRole("button", { name: "Import" }));
  expect(onImport).toHaveBeenCalled();
});
