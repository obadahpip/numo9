import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-01 items screens on a mocked API: the items list (T16 — badges, category tree, type chips,
 * search). Rules are tested on the real API in backend/tests/test_items_*.
 */
const ORG = "acme";
const CHAIR = "11111111-0000-4000-8000-000000000001";
const SV = "11111111-0000-4000-8000-000000000002";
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
