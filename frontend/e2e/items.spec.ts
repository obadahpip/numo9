import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { CUSTOMER, REVENUE, mockInvoiceEditor } from "./invoices-fixtures";

/**
 * H-01 items screens on a mocked API: the items list (T16 — badges, category tree, type chips,
 * search) and the item editor (T17 — flow F1 steps 1–4: a tracked item on a fresh organisation,
 * the inventory and COGS accounts preview, save) and the price lists screen (T19 — bulk +5 % with
 * a preview of old and new prices). Rules are tested on the real API in
 * backend/tests/test_items_*.
 */
const ORG = "acme";
const CHAIR = "11111111-0000-4000-8000-000000000001";
const SV = "11111111-0000-4000-8000-000000000002";
const LIST = "33333333-0000-4000-8000-000000000001";
const CHAIRS = "22222222-0000-4000-8000-000000000002";

const row = (over: Record<string, unknown> = {}) => ({
  id: CHAIR,
  code: "CH-100",
  name: "Oak dining chair",
  type: "tracked",
  sku: "CH-100-OAK",
  barcode: "0012345678905",
  category: { id: CHAIRS, name: "Chairs", depth: 1 },
  sales_price: "150.0000",
  purchase_price: "93.0000",
  is_sold: true,
  is_purchased: true,
  status: "active",
  archived: false,
  on_hand: null,
  margin_pct: "38.0",
  image: null,
  thumbnail: null,
  updated_at: "2026-11-30T10:00:00Z",
  ...over,
});
const service = row({
  id: SV,
  code: "SV-1",
  name: "Design consultation",
  type: "service",
  sku: null,
  barcode: null,
  category: null,
  purchase_price: null,
  margin_pct: null,
});
const detail = (over: Record<string, unknown> = {}) => ({
  ...row(),
  description: "",
  sales_account: null,
  purchase_account: null,
  inventory_account: { id: "a-1500", code: "1500", name: "Inventory" },
  cogs_account: { id: "a-5000", code: "5000", name: "Cost of goods sold" },
  sales_tax_code: null,
  purchase_tax_code: null,
  sales_tax_key: "",
  purchase_tax_key: "",
  custom_fields: {},
  image_urls: null,
  archived_at: null,
  created_at: "2026-11-30T10:00:00Z",
  category_path: [],
  ...over,
});

async function mockCatalog(page: Page) {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/views?*", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/o/acme/inventory/categories", (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: CHAIRS,
            name: "Chairs",
            full_name: "Chairs",
            depth: 1,
            sort: 0,
            parent: null,
            item_count: 1,
          },
        ],
      },
    }),
  );
  await page.route("**/api/v1/o/acme/inventory/items?*", (r) => {
    const params = new URL(r.request().url()).searchParams;
    const types = (params.get("type") ?? "").split(",").filter(Boolean);
    const q = params.get("q") ?? "";
    let results = [row(), service];
    if (types.length) results = results.filter((i) => types.includes(i.type as string));
    if (q) results = results.filter((i) => i.barcode === q || String(i.name).includes(q));
    return r.fulfill({
      json: {
        results,
        count: results.length,
        next_offset: null,
        type_counts: { tracked: 1, untracked: 0, service: 1 },
        inventory_included: true,
      },
    });
  });
  await page.route("**/api/v1/o/acme/inventory/items", (r) =>
    r.fulfill({ json: { results: [row(), service], count: 2, next_offset: null } }),
  );
}

test("items list: badges, category tree, type chips and a barcode search", async ({ page }) => {
  await mockCatalog(page);
  await page.goto(`/o/${ORG}/inventory/items`);
  await expect(page.getByRole("heading", { name: "Items", level: 1 })).toBeVisible();
  const grid = page.getByRole("grid", { name: "Items" });
  await expect(grid.getByText("Oak dining chair")).toBeVisible();
  await expect(grid.getByText("38.0 %")).toBeVisible();
  await expect(grid.getByText("Counted once stock is set up")).toBeVisible();
  await page.getByRole("button", { name: "Services (1)" }).click();
  await expect(grid.getByText("Oak dining chair")).toHaveCount(0);
  await page.getByRole("button", { name: "All types (2)" }).click();
  await page.getByRole("searchbox").fill("0012345678905");
  await expect(grid.getByText("Design consultation")).toHaveCount(0);
  await expect(grid.getByText("Oak dining chair")).toBeVisible();
  await expectAccessible(page);
});

test("item editor: a first tracked item with the accounts preview (F1 steps 1–4)", async ({
  page,
}) => {
  await mockCatalog(page);
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({ json: { results: [], count: 0 } }),
  );
  await page.route("**/api/v1/o/acme/tax/codes?*", (r) => r.fulfill({ json: { results: [] } }));
  await page.route("**/api/v1/o/acme/inventory/items/account-preview", (r) =>
    r.fulfill({
      json: {
        needs_confirmation: true,
        accounts: [
          {
            role: "inventory",
            action: "create",
            code: "1500",
            name: "Inventory",
            gifi: "1121",
            account: null,
          },
          {
            role: "cogs",
            action: "create",
            code: "5000",
            name: "Cost of goods sold",
            gifi: "8320",
            account: null,
          },
        ],
      },
    }),
  );
  let sent: Record<string, unknown> = {};
  await page.route("**/api/v1/o/acme/inventory/items", async (r) => {
    if (r.request().method() !== "POST") return r.fallback();
    sent = r.request().postDataJSON() as Record<string, unknown>;
    return r.fulfill({ status: 201, json: detail({ name: sent.name, code: sent.code }) });
  });
  await page.route(`**/api/v1/o/acme/inventory/items/${CHAIR}`, (r) =>
    r.fulfill({ json: detail() }),
  );
  await page.goto(`/o/${ORG}/inventory/items/new`);
  await page.getByLabel("Name", { exact: true }).fill("Oak dining chair");
  await page.getByLabel("Code", { exact: true }).fill("CH-100");
  await page.getByRole("radio", { name: /Tracked stock/ }).check();
  await expect(page.getByText("1500 Inventory")).toBeVisible();
  await expect(page.getByText("5000 Cost of goods sold")).toBeVisible();
  await page.getByLabel("Sale price").fill("150");
  await page.getByRole("button", { name: "Save item" }).click();
  await expect.poll(() => sent.provision_accounts).toBe(true);
  expect(sent.type).toBe("tracked");
  await expect(page).toHaveURL(new RegExp(`/inventory/items/${CHAIR}$`));
  await expectAccessible(page);
});

test("price lists: a bulk +5 % change previews old and new prices", async ({ page }) => {
  await mockCatalog(page);
  await page.route("**/api/v1/o/acme/inventory/price-lists", (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: LIST,
            name: "Wholesale",
            currency: "CAD",
            tax_inclusive: false,
            is_default: false,
            item_count: 1,
            customer_count: 0,
          },
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/acme/inventory/price-lists/${LIST}/items`, (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: "e1",
            item: { id: CHAIR, code: "CH-100", name: "Oak dining chair" },
            price: "120.0000",
            min_qty: "1",
            valid_from: null,
            valid_to: null,
          },
        ],
      },
    }),
  );
  const applied: boolean[] = [];
  await page.route(`**/api/v1/o/acme/inventory/price-lists/${LIST}/bulk-change`, (r) => {
    const body = r.request().postDataJSON() as { apply: boolean };
    applied.push(body.apply);
    return r.fulfill({
      json: {
        applied: body.apply,
        percent: "5",
        count: 1,
        results: [
          {
            id: "e1",
            item: { id: CHAIR, code: "CH-100", name: "Oak dining chair" },
            min_qty: "1",
            old_price: "120.0000",
            new_price: "126.0000",
          },
        ],
      },
    });
  });
  await page.goto(`/o/${ORG}/inventory/price-lists`);
  await page.getByRole("button", { name: /Wholesale/ }).click();
  await page.getByLabel("Change by (%)").fill("5");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByText("$126.00")).toBeVisible();
  await page.getByRole("button", { name: "Apply to 1 price" }).click();
  await expect.poll(() => applied).toEqual([false, true]);
  await expectAccessible(page);
});

test("invoice line: picking an item fills description, account and price (T20)", async ({
  page,
}) => {
  const state = await mockInvoiceEditor(page);
  await page.route("**/api/v1/o/acme/inventory/items?*", (r) =>
    r.fulfill({
      json: {
        results: [row({ is_sold: true }), service],
        count: 2,
        next_offset: null,
        type_counts: { tracked: 1, untracked: 0, service: 1 },
        inventory_included: true,
      },
    }),
  );
  await page.route("**/api/v1/o/acme/inventory/prices/resolve?*", (r) =>
    r.fulfill({
      json: {
        item: {
          id: CHAIR,
          code: "CH-100",
          name: "Oak dining chair",
          type: "tracked",
          is_tracked: true,
          is_service: false,
        },
        description: "Oak dining chair",
        account: { id: REVENUE, code: "4000", name: "Sales" },
        tax_code: null,
        tax_key: "",
        price: {
          price: "135.0000",
          currency: "CAD",
          source: "price_list",
          label: "Wholesale price list",
          tax_inclusive: false,
        },
      },
    }),
  );
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/o/${ORG}/sales/invoices/new`);
  const form = page.getByRole("form", { name: "New invoice" });
  await expect(form.getByRole("option", { name: "Maple Leaf Supply Ltd." })).toBeAttached();
  await form.getByRole("combobox", { name: "Customer" }).selectOption(CUSTOMER);
  const picker = page.getByRole("combobox", { name: "Item, line 1" });
  await picker.fill("CH-100");
  await page.getByRole("option", { name: /CH-100 Oak dining chair/ }).click();
  await expect(page.getByRole("textbox", { name: "Description, line 1" })).toHaveValue(
    "Oak dining chair",
  );
  await expect(page.getByRole("textbox", { name: "Unit price, line 1" })).toHaveValue("135.00");
  await expect(page.getByText("Price: Wholesale price list")).toBeVisible();
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect.poll(() => state.posts.length).toBeGreaterThan(0);
  expect(state.posts[0]?.body).toMatchObject({ lines: [{ item: CHAIR, account: REVENUE }] });
});
