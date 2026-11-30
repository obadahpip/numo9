import { expect, test, type Page } from "@playwright/test";

import { mockBillEditor } from "./bills-fixtures";
import { CUSTOMER, mockInvoiceEditor } from "./invoices-fixtures";
import { ORG, SUPPLIER, mockOrderEditor } from "./purchase-orders-fixtures";

/**
 * H-02-T13 on a mocked API: the Unit column next to Qty on purchase order, bill and invoice
 * lines; typing "2 box" in the quantity sets qty 2 and unit box (base qty 24 ea for an item with
 * 1 box = 12 ea), "3bx" works too, a unit without a conversion is listed but disabled, and the
 * saved line carries the unit. The server's computation is tested in
 * backend/tests/test_documents_line_unit_hook.py. (GRN and stock adjustment lines arrive with
 * H-04.)
 */
const CHAIR = "11111111-0000-4000-8000-000000000001";

const unit = (code: string, name: string, dimension = "count", aliases: string[] = []) => ({
  id: `unit-${code}`,
  code,
  name,
  name_i18n: { "en-ca": name },
  dimension,
  is_system: true,
  position: 0,
  aliases,
  in_use: null,
  conversions: [],
});
const UNITS = [
  unit("ea", "Each", "count", ["each", "pcs"]),
  unit("box", "Box", "count", ["boxes", "bx"]),
  unit("case", "Case", "count", ["cases", "cs"]),
  unit("kg", "Kilogram", "mass", ["kilo"]),
];
const ref = (code: string) => ({ id: `unit-${code}`, code, name: code });

async function mockUnits(page: Page, side: "sales" | "purchase") {
  await page.route(`**/api/v1/o/${ORG}/inventory/units`, (r) =>
    r.fulfill({ json: { results: UNITS, counts: {} } }),
  );
  await page.route(`**/api/v1/o/${ORG}/inventory/conversions?*`, (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: "cv-1",
            item: { id: CHAIR, code: "CH-100", name: "Oak dining chair" },
            scope: "item",
            from_unit: ref("box"),
            to_unit: ref("ea"),
            factor: "12",
            label: "1 box = 12 ea",
          },
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/inventory/items?*`, (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: CHAIR,
            code: "CH-100",
            name: "Oak dining chair",
            type: "untracked",
            sku: null,
            barcode: null,
            category: null,
            sales_price: "60.0000",
            purchase_price: "60.0000",
            is_sold: true,
            is_purchased: true,
            status: "active",
            archived: false,
            on_hand: null,
            margin_pct: null,
            image: null,
            thumbnail: null,
            updated_at: "2026-11-30T10:00:00Z",
          },
        ],
        count: 1,
        next_offset: null,
        type_counts: { tracked: 0, untracked: 1, service: 0 },
        inventory_included: true,
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/inventory/items/${CHAIR}`, (r) =>
    r.fulfill({
      json: {
        id: CHAIR,
        code: "CH-100",
        name: "Oak dining chair",
        base_unit: ref("ea"),
        purchase_unit: null,
        sales_unit: null,
        quantity_precision: 4,
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/inventory/prices/resolve?*`, (r) =>
    r.fulfill({
      json: {
        item: {
          id: CHAIR,
          code: "CH-100",
          name: "Oak dining chair",
          type: "untracked",
          is_tracked: false,
          is_service: false,
        },
        description: "Oak dining chair",
        account: null,
        tax_code: null,
        tax_key: "",
        price: {
          price: "60.0000",
          currency: "CAD",
          source: "base",
          label: "",
          tax_inclusive: false,
        },
        side,
      },
    }),
  );
}

async function typeTwoBoxes(page: Page) {
  const picker = page.getByRole("combobox", { name: "Item, line 1" });
  await picker.fill("CH-100");
  await page.getByRole("option", { name: /CH-100 Oak dining chair/ }).click();
  const unitPicker = page.getByRole("combobox", { name: "Unit, line 1" });
  await expect(unitPicker).toHaveValue("unit-ea");
  const qty = page.getByRole("textbox", { name: "Qty, line 1" });
  await qty.fill("2 box");
  await qty.press("Tab");
  await expect(qty).toHaveValue("2");
  await expect(unitPicker).toHaveValue("unit-box");
  await expect(page.getByText("24 ea")).toBeVisible();
  await expect(unitPicker.getByRole("option", { name: "kg — no conversion" })).toBeDisabled();
  await qty.fill("3bx");
  await qty.press("Tab");
  await expect(qty).toHaveValue("3");
  await expect(page.getByText("36 ea")).toBeVisible();
}

test("purchase order line: typing 2 box sets the unit and the quantity", async ({ page }) => {
  const posted = await mockOrderEditor(page);
  await mockUnits(page, "purchase");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/o/${ORG}/purchases/orders/new`);
  const form = page.getByRole("form", { name: "New purchase order" });
  await form.getByRole("combobox", { name: "Supplier" }).selectOption(SUPPLIER);
  await typeTwoBoxes(page);
  await page.getByRole("button", { name: /Save/ }).first().click();
  await expect.poll(() => posted.length).toBeGreaterThan(0);
  expect(posted[0]).toMatchObject({ lines: [{ item: CHAIR, unit: "unit-box", quantity: "3" }] });
});

test("bill line: typing 2 box sets the unit and the quantity", async ({ page }) => {
  const posted = await mockBillEditor(page);
  await mockUnits(page, "purchase");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/o/${ORG}/purchases/bills/new`);
  await typeTwoBoxes(page);
  await page.getByRole("button", { name: /Save/ }).first().click();
  await expect.poll(() => posted.length).toBeGreaterThan(0);
  expect(posted[0]).toMatchObject({ lines: [{ item: CHAIR, unit: "unit-box", quantity: "3" }] });
});

test("invoice line: typing 2 box sets the unit and the quantity", async ({ page }) => {
  const state = await mockInvoiceEditor(page);
  await mockUnits(page, "sales");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/o/${ORG}/sales/invoices/new`);
  const form = page.getByRole("form", { name: "New invoice" });
  await expect(form.getByRole("option", { name: "Maple Leaf Supply Ltd." })).toBeAttached();
  await form.getByRole("combobox", { name: "Customer" }).selectOption(CUSTOMER);
  await typeTwoBoxes(page);
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect.poll(() => state.posts.length).toBeGreaterThan(0);
  expect(state.posts[0]?.body).toMatchObject({
    lines: [{ item: CHAIR, unit: "unit-box", quantity: "3" }],
  });
});
