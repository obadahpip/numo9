import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";
import { BILL, EXPENSE, mockBillEditor, savedBill } from "./bills-fixtures";

/**
 * H-05 costing screens on a mocked API: the inventory settings costing card (T13 — method, location
 * costing, fiscal-year start, the server's refusal as sent, scheduled change and history) and the
 * landed-cost dialog on a posted bill's line (T14 — receipts, basis, preview from the API, apply).
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory`;

const settings = (over: Record<string, unknown> = {}) => ({
  current: {
    method: "average",
    method_label: "Moving average",
    per_location: false,
    effective_from: null,
  },
  scheduled: [],
  history: [],
  fiscal_year_starts: ["2026-01-01", "2027-01-01"],
  latest_movement: "2025-12-30",
  ...over,
});

async function mockSettings(page: Page) {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/costing-settings`, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: settings() });
    sent.push(jsonBody(route));
    if (sent.length === 1) {
      return route.fulfill({
        status: 400,
        json: {
          code: "inventory.costing.movements_after",
          field: "effective_from",
          detail:
            "Stock movements are already dated 2 Mar 2026, on or after 1 Jan 2026: they were costed with the current method. Choose a fiscal-year start after 2 Mar 2026.",
        },
      });
    }
    const fifo = {
      method: "fifo",
      method_label: "FIFO (first in, first out)",
      per_location: true,
      effective_from: "2027-01-01",
    };
    return route.fulfill({
      json: settings({
        scheduled: [fifo],
        history: [{ ...fifo, set_by: "Dana Lee", set_at: "2026-11-28T10:00:00Z", in_force: false }],
      }),
    });
  });
  return sent;
}

test("costing card: choose FIFO per location from a fiscal-year start; refusal shown", async ({
  page,
}) => {
  const sent = await mockSettings(page);
  await page.goto(`/o/${ORG}/inventory/settings`);
  const card = page.locator("[data-costing-card]");
  await expect(card.getByRole("heading", { name: "Costing" })).toBeVisible();
  await expect(card.locator("[data-costing-summary]")).toContainText(
    "In force: Moving average, organisation-wide.",
  );
  await card.getByRole("radio", { name: /FIFO/ }).click();
  await card.getByRole("checkbox", { name: /Cost each location separately/ }).click();
  await card.getByLabel("Effective from").selectOption("2026-01-01");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("alert")).toContainText(
    "Choose a fiscal-year start after 2 Mar 2026",
  );
  expect(sent[0]).toEqual({ method: "fifo", per_location: true, effective_from: "2026-01-01" });
  await card.getByLabel("Effective from").selectOption("2027-01-01");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("status")).toHaveText("Costing change saved.");
  await expect(card.locator("[data-costing-summary]")).toContainText(
    "Scheduled: FIFO (first in, first out), per location from 2027-01-01.",
  );
  await expect(page.locator("[data-costing-history]")).toContainText("scheduled · Dana Lee");
  await expectAccessible(page);
});

const receipt = (id: string, code: string, qty: string, value: string, same: boolean) => ({
  id,
  date: "2026-11-12",
  item: { id: `item-${code}`, code, name: code, sku: null, base_unit: "ea" },
  location: { id: "main", code: "MAIN", name: "Main Warehouse" },
  qty,
  value,
  source: { type: "purchases.goods_receipt", id: `g-${id}`, label: "Receipt PO-0018", url: null },
  same_supplier: same,
});

test("landed-cost dialog: choose receipts, basis, API preview, apply", async ({ page }) => {
  await mockBillEditor(page);
  const freight = {
    id: "l9",
    position: 0,
    description: "Freight from Toronto",
    quantity: "1.0000",
    unit_price: "100.0000",
    discount_type: "none",
    discount_value: "0",
    account: { id: EXPENSE, code: "6200", name: "Freight in" },
    tax_code: null,
    tracking: {},
    po_line: null,
    item: null,
    net: "100.00",
    tax_amount: "0.00",
    amount: "100.00",
  };
  await page.route(`**/api/v1/o/${ORG}/bills/${BILL}`, (r) =>
    r.fulfill({
      json: savedBill({
        status: "awaiting_payment",
        status_label: "Awaiting payment",
        number: "B-0042",
        lines: [freight],
      }),
    }),
  );
  let allocated = false;
  await page.route(`${API}/landed-costs?bill=*`, (r) =>
    r.fulfill({
      json: {
        results: allocated
          ? [
              {
                id: "a1",
                bill_line: "l9",
                basis: "value",
                amount: "100.00",
                date: "2026-11-20",
                status: "applied",
                to_inventory: "74.84",
                to_cogs: "25.16",
                journal: { id: "j1", number: "JE-000101", url: `/o/${ORG}/accounting/journals/j1` },
                reversal_journal: null,
                lines: [],
              },
            ]
          : [],
      },
    }),
  );
  await page.route(`${API}/landed-costs/receipts*`, (r) =>
    r.fulfill({
      json: {
        bill_line: "l9",
        results: [
          receipt("r1", "CH-100", "20", "1159.00", true),
          receipt("r2", "TB-200", "4", "684.00", true),
          receipt("r3", "CH-100", "10", "579.50", false),
        ],
      },
    }),
  );
  const previews: Record<string, unknown>[] = [];
  await page.route(`${API}/landed-costs/preview`, (r) => {
    const body = jsonBody(r);
    previews.push(body);
    return r.fulfill({
      json: {
        bill_line: "l9",
        basis: body.basis,
        amount: "100.00",
        date: "2026-11-20",
        to_inventory: "74.84",
        to_cogs: "25.16",
        lines: [
          {
            receipt: receipt("r1", "CH-100", "20", "1159.00", true),
            basis_value: "1159.00",
            amount: "62.89",
            on_hand_qty: "12",
            to_inventory: "37.73",
            to_cogs: "25.16",
          },
          {
            receipt: receipt("r2", "TB-200", "4", "684.00", true),
            basis_value: "684.00",
            amount: "37.11",
            on_hand_qty: "4",
            to_inventory: "37.11",
            to_cogs: "0.00",
          },
        ],
      },
    });
  });
  const applied: Record<string, unknown>[] = [];
  await page.route(`${API}/landed-costs`, (r) => {
    applied.push(jsonBody(r));
    allocated = true;
    return r.fulfill({ status: 201, json: { id: "a1", status: "applied" } });
  });
  await page.goto(`/o/${ORG}/purchases/bills/${BILL}`);
  const panel = page.locator("[data-landed-cost]");
  await expect(panel).toContainText("Freight from Toronto · 100.00");
  await panel.getByRole("button", { name: "Allocate to receipts" }).click();
  const dialog = page.getByRole("dialog", { name: "Allocate 100.00 to receipts" });
  await expect(dialog.getByText("Same supplier")).toHaveCount(2);
  await dialog.getByRole("checkbox", { name: /CH-100 · 20 ea · 1159.00/ }).click();
  await dialog.getByRole("checkbox", { name: /TB-200 · 4 ea · 684.00/ }).click();
  await expect(dialog.locator("[data-preview-total]")).toHaveText(
    "Total 100.00: Inventory 74.84, COGS 25.16",
  );
  await expect(dialog.locator('[data-preview-line="r1"]')).toContainText(
    "CH-100: 62.89 — on hand 12 → Inventory 37.73; sold → COGS 25.16",
  );
  await dialog.getByRole("radio", { name: "By weight" }).click();
  await dialog.locator('[data-weight="r1"]').fill("120");
  await expect.poll(() => previews.at(-1)?.basis).toBe("weight");
  await expect.poll(() => (previews.at(-1)?.weights as Record<string, string>)?.r1).toBe("120");
  await dialog.getByRole("radio", { name: "By value" }).click();
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Apply" }).click();
  await expect(dialog).toBeHidden();
  expect(applied[0]).toMatchObject({ bill_line: "l9", receipts: ["r1", "r2"], basis: "value" });
  await expect(panel.locator('[data-allocation="applied"]')).toContainText(
    "Total 100.00: Inventory 74.84, COGS 25.16",
  );
  await expect(panel.getByRole("button", { name: "Allocate to receipts" })).toHaveCount(0);
});
