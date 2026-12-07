import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { AuditReportRow, Batch } from "./api";
import { ImportAuditReport } from "./ImportAuditReport";

/** T-01-T50 — the import audit report: rows with source and before → after; export = screen. */
const ROWS: AuditReportRow[] = [
  {
    when: "2026-12-07T10:00:00+00:00",
    action: "contacts.contact.created",
    record_type: "contacts.Contact",
    record: "Lakeshore Paddle Club",
    file: "contacts.csv",
    row: "2",
    changes: "display_name: — → Lakeshore Paddle Club",
  },
];
let urls: string[];
beforeEach(() => {
  urls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        return { body: { count: ROWS.length, results: ROWS } };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("shows the rows with their source and exports the same filter", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ImportAuditReport org="acme" batch={{ id: "b1" } as Batch} />);
  await user.click(screen.getByRole("button", { name: "Show the import audit report" }));
  const table = await screen.findByRole("table");
  expect(within(table).getByText("contacts.csv, row 2")).toBeInTheDocument();
  expect(within(table).getByText("display_name: — → Lakeshore Paddle Club")).toBeInTheDocument();
  await user.selectOptions(screen.getByRole("combobox"), "created");
  expect(urls.at(-1)).toContain("action=created");
  expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    "/api/v1/o/acme/imports/xero/batches/b1/audit/export?file_type=csv&action=created",
  );
});
