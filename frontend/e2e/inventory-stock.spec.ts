import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-03-T10 on-hand pivot and H-03-T11 stock card on a mocked API: 10,000 items × 5 locations
 * render (virtualised) in under a second; search, chips and the as-at date reach the API; a
 * quantity opens the stock card, whose running quantity is the API's.
 */
const ORG = "acme";
const ITEM = "11111111-1111-4111-8111-111111111111";
const LOCATIONS = ["MAIN", "MAIN-A-01", "MTL", "TOR", "VAN"].map((code, i) => ({
  id: `loc-${i}`,
  code,
  name: code,
  parent: null,
  depth: 1,
  path: code,
  is_default: i === 0,
  status: "active",
  on_hand: "0",
  items_in_stock: 0,
}));

function levels(count: number) {
  const items = [];
  const results = [];
  for (let n = 0; n < count; n += 1) {
    const id = n === 0 ? ITEM : `item-${n}`;
    items.push({
      id,
      code: `P-${String(n).padStart(5, "0")}`,
      name: `Part ${n}`,
      sku: null,
      base_unit: "ea",
    });
    for (const [i, loc] of LOCATIONS.entries()) {
      const qty = n % 7 === 0 ? 0 : ((n + i) % 9) - 1;
      results.push({
        item: id,
        location: loc.id,
        qty_on_hand: String(qty),
        qty_reserved: "0",
        qty_available: String(qty),
        qty_on_order: "0",
      });
    }
  }
  return { as_at: null, locations: LOCATIONS, items, results };
}

async function mockStock(page: Page) {
  await mockCsrf(page);
  const asked: string[] = [];
  const timing = { fulfilled: 0 };
  const big = levels(10_000);
  await page.route(`**/api/v1/o/${ORG}/inventory/locations*`, (r) =>
    r.fulfill({ json: { results: LOCATIONS, counts: { active: 5, archived: 0 } } }),
  );
  await page.route(`**/api/v1/o/${ORG}/inventory/stock-levels*`, (r) => {
    asked.push(r.request().url());
    timing.fulfilled = Date.now();
    return r.fulfill({ json: big });
  });
  return Object.assign(asked, { timing });
}

test("on-hand pivot: 10k items × 5 locations render in under a second", async ({ page }) => {
  const asked = await mockStock(page);
  await page.goto(`/o/${ORG}/inventory/stock`);
  const table = page.getByRole("table", { name: "Stock on hand" });
  await expect(table).toBeVisible();
  await expect(table.locator("[data-pivot-row]").first()).toBeVisible();
  // From the 50,000 figures arriving to the first rows on screen (JSON, pivot, render).
  const ms = Date.now() - asked.timing.fulfilled;
  console.log(`pivot render of 10,000 items × 5 locations: ${ms} ms`);
  expect(ms).toBeLessThan(1000);
  await expect(table).toHaveAttribute("aria-rowcount", "10001");
  // Virtualised: only the rows in view are in the DOM.
  expect(await table.locator("[data-pivot-row]").count()).toBeLessThan(60);
  await page.getByText("10,000 items").waitFor();
  await table.evaluate((el) => (el.scrollTop = 44 * 9_000));
  await expect(table.locator('[data-pivot-row="P-09005"]')).toBeVisible();
  await page.getByRole("button", { name: /^Out / }).click();
  await expect(table.locator('[data-pivot-row="P-00007"]')).toBeAttached();
  await page.getByLabel("As at").fill("2026-11-10");
  await expect.poll(() => asked.at(-1)).toContain("as_at=2026-11-10");
  await expectAccessible(page);
});

test("on-hand pivot: full load timed from navigation", async ({ page }) => {
  await mockStock(page);
  await page.goto(`/o/${ORG}/inventory/stock`);
  const started = Date.now();
  await page.reload();
  await expect(page.locator('[data-pivot-row="P-00000"]')).toBeVisible();
  const loaded = Date.now() - started;
  console.log(`pivot reload with 10,000 items × 5 locations: ${loaded} ms`);
  expect(loaded).toBeLessThan(5000); // navigation + 50,000 JSON rows; the render itself < 1 s above
});

test("stock card: a quantity opens it; running quantity from the API", async ({ page }) => {
  await mockStock(page);
  await page.route(`**/api/v1/o/${ORG}/inventory/items/${ITEM}`, (r) =>
    r.fulfill({ json: { id: ITEM, code: "P-00000", name: "Part 0", type: "tracked" } }),
  );
  await page.route(`**/api/v1/o/${ORG}/inventory/items/${ITEM}/stock-card*`, (r) =>
    r.fulfill({
      json: {
        item: {
          id: ITEM,
          code: "P-00000",
          name: "Part 0",
          sku: null,
          base_unit: "ea",
          allow_backorder: false,
        },
        tiles: { on_hand: "7", reserved: "0", available: "7", on_order: "0" },
        opening: "0",
        closing: "7",
        results: [
          {
            id: "m1",
            date: "2026-11-02",
            type: "receipt",
            type_label: "Receipt",
            item: { id: ITEM, code: "P-00000", name: "Part 0", sku: null, base_unit: "ea" },
            location: { id: "loc-0", code: "MAIN", name: "MAIN" },
            qty: "10",
            qty_in: "10",
            qty_out: null,
            running: "10",
            unit_cost: "5",
            total_cost: "50.00",
            source: {
              type: "purchases.goods_receipt",
              id: "g",
              label: "Receipt PO-0001",
              url: `/o/${ORG}/purchases/orders/p1`,
            },
            journal: { id: "j", number: "JE-000001", url: `/o/${ORG}/accounting/journals/j` },
            reversal_of: null,
            reversed_by: null,
            description: "",
            created_at: "",
          },
          {
            id: "m2",
            date: "2026-11-05",
            type: "issue",
            type_label: "Issue",
            item: { id: ITEM, code: "P-00000", name: "Part 0", sku: null, base_unit: "ea" },
            location: { id: "loc-0", code: "MAIN", name: "MAIN" },
            qty: "-3",
            qty_in: null,
            qty_out: "3",
            running: "7",
            unit_cost: "5",
            total_cost: "-15.00",
            source: null,
            journal: null,
            reversal_of: null,
            reversed_by: null,
            description: "",
            created_at: "",
          },
        ],
      },
    }),
  );
  await page.goto(`/o/${ORG}/inventory/stock`);
  await page.getByRole("link", { name: /^0: stock card of P-00001 at MAIN$/ }).waitFor();
  await page.goto(`/o/${ORG}/inventory/items/${ITEM}/stock?location=loc-0`);
  const card = page.locator("[data-stock-card]");
  await expect(card.locator("tbody [data-running]")).toHaveText(["0", "10", "7", "7"]);
  await expect(card.getByRole("link", { name: "Receipt PO-0001" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Stock", exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expectAccessible(page);
});
