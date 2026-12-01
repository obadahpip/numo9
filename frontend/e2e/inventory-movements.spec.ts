import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-04-T16 movement list and drill links on a mocked API: rows with source and journal links,
 * type chips and filters reaching the API, the document filter (from an editor) and the journal
 * filter — and the journal viewer's "Stock movements" link back to them (drill both ways).
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory`;
const J = "cccccccc-cccc-4ccc-8ccc-cccccccccccc";

const move = (id: string, over: Record<string, unknown>) => ({
  id,
  date: "2026-11-25",
  type: "issue",
  type_label: "Issue",
  item: { id: "item-table", code: "TB-200", name: "Maple table", sku: null, base_unit: "ea" },
  location: { id: "main", code: "MAIN", name: "Main Warehouse" },
  qty: "-8",
  qty_in: null,
  qty_out: "8",
  unit_cost: "310",
  total_cost: "-2480.00",
  source: {
    type: "sales.invoice_revision",
    id: "rev1",
    label: "Invoice INV-0412-1",
    url: `/o/${ORG}/sales/invoices/i1`,
  },
  journal: { id: J, number: "JE-001031", url: `/o/${ORG}/accounting/journals/${J}` },
  reversal_of: null,
  reversed_by: null,
  description: "",
  created_at: "",
  ...over,
});

async function mockMovements(page: Page) {
  await mockCsrf(page);
  const asked: string[] = [];
  await page.route(`${API}/locations*`, (r) =>
    r.fulfill({
      json: {
        results: [{ id: "main", code: "MAIN", name: "Main Warehouse", path: "Main Warehouse" }],
        counts: {},
      },
    }),
  );
  await page.route(`${API}/movements*`, (r) => {
    asked.push(r.request().url());
    return r.fulfill({
      json: {
        results: [
          move("m1", {}),
          move("m2", {
            type: "transfer_in",
            type_label: "Transfer in",
            qty: "6",
            qty_in: "6",
            qty_out: null,
            total_cost: "347.70",
            source: {
              type: "inventory.transfer",
              id: "t1",
              label: "TRF-0007",
              url: `/o/${ORG}/inventory/transfers/t1`,
            },
            journal: null,
          }),
          move("m3", { qty: "10", reversal_of: "m0", total_cost: "3100.00" }),
        ],
        count: 3,
        counts: { issue: 2, transfer_in: 1, reversal: 1 },
        next_offset: null,
      },
    });
  });
  return asked;
}

test("movement list: links to the document and the journal, chips and filters", async ({
  page,
}) => {
  const asked = await mockMovements(page);
  await page.goto(`/o/${ORG}/inventory/movements`);
  const table = page.getByRole("table", { name: "Stock movements" });
  await expect(table.getByRole("row")).toHaveCount(4);
  await expect(table.getByRole("link", { name: "Invoice INV-0412-1" }).first()).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/invoices/i1`,
  );
  await expect(table.getByRole("link", { name: "JE-001031" }).first()).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/${J}`,
  );
  await expect(table.locator('[data-movement="m2"]').getByText("No journal")).toBeVisible();
  await expect(table.locator('[data-movement="m3"]').getByText("Issue ↺")).toBeVisible();
  await page.getByRole("button", { name: "Transfer in 1" }).click();
  await expect.poll(() => asked.at(-1)).toContain("type=transfer_in");
  await page.getByRole("button", { name: "Reversals 1" }).click();
  await expect.poll(() => asked.at(-1)).toContain("type=reversal");
  await page.getByLabel("From").fill("2026-11-01");
  await expect.poll(() => asked.at(-1)).toContain("from=2026-11-01");
  await expectAccessible(page);
});

test("drill both ways: journal viewer → its movements; document filter", async ({ page }) => {
  const asked = await mockMovements(page);
  await page.route(`**/api/v1/o/${ORG}/journals/${J}`, (r) =>
    r.fulfill({
      json: {
        id: J,
        number: "JE-001031",
        date: "2026-11-25",
        type: "sales",
        status: "posted",
        narration: "Cost of goods sold — invoice INV-0412-1",
        source: { type: "sales.invoice_revision", id: "rev1" },
        book_scope: "both",
        total: "2480.00",
        lines: [],
        books: {},
        reversal_of: null,
        reversed_by: null,
        posted_at: "2026-11-25T12:00:00Z",
        posted_by: { id: "u1", name: "Dana Lee" },
        audit: [
          { action: "ledger.journalentry.posted", by: "Dana Lee", at: "2026-11-25T12:00:00Z" },
        ],
      },
    }),
  );
  await page.goto(`/o/${ORG}/accounting/journals/${J}`);
  const link = page.getByRole("link", { name: "Open the stock movements of this journal" });
  await expect(link).toHaveAttribute("href", `/o/${ORG}/inventory/movements?journal=${J}`);
  await link.click();
  await expect(page.getByText("Movements posted by one journal")).toBeVisible();
  await expect.poll(() => asked.at(-1)).toContain(`journal=${J}`);
  await page.goto(`/o/${ORG}/inventory/movements?source_type=inventory.transfer&source_id=t1`);
  await expect(page.getByText("Movements of one document")).toBeVisible();
  await expect.poll(() => asked.at(-1)).toContain("source_type=inventory.transfer&source_id=t1");
});
