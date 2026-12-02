import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-07-T13 — flow F2 on a mocked API: Inventory → Reorder shows the suggestions grouped by
 * supplier (count badge, MOQ rounding, EOQ note), the rows with a supplier are pre-selected,
 * `Space` toggles a focused row, `p` creates the draft POs, the review drawer lists them with
 * their editor links and submits them for approval; the page passes axe.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const MAIN = { id: "main", code: "MAIN", name: "Main Warehouse" };
const item = (id: string, code: string, name: string) => ({
  id,
  code,
  name,
  sku: null,
  base_unit: "ea",
});
const row = (over: Record<string, unknown>) => ({
  rule: "r1",
  item: item("i1", "CH-100", "Oak dining chair"),
  location: MAIN,
  on_hand: "12",
  available: "12",
  on_order: "6",
  reorder_point: "20",
  reorder_qty: "48",
  max_level: "120",
  alert_on: "on_hand",
  eoq: null,
  eoq_status: "off",
  moq: null,
  base_qty: "102",
  qty: "102",
  below: true,
  covered: false,
  supplier: { id: "cedar", name: "Cedar Supply Co." },
  unit_cost: "18.5000",
  amount: "1887.00",
  ...over,
});
const SUGGESTIONS = {
  count: 2,
  groups: [
    {
      supplier: { id: "cedar", name: "Cedar Supply Co." },
      total: "4191.00",
      rows: [
        row({}),
        row({
          rule: "r2",
          item: item("i2", "TB-200", "Maple table"),
          base_qty: "30",
          qty: "36",
          moq: "12",
          eoq_status: "unavailable",
        }),
      ],
    },
  ],
};

test("F2: suggestions → create draft POs → review drawer → submit", async ({ page }) => {
  await mockCsrf(page);
  const posted: unknown[] = [];
  const submitted: string[] = [];
  await page.route(`${API}/inventory/reorder/suggestions*`, (r) =>
    r.fulfill({ json: SUGGESTIONS }),
  );
  await page.route(`${API}/inventory/locations*`, (r) =>
    r.fulfill({ json: { results: [], counts: {} } }),
  );
  await page.route(`${API}/contacts?*`, (r) =>
    r.fulfill({ json: { results: [], count: 0, next_offset: null, role_counts: {} } }),
  );
  await page.route(`${API}/inventory/reorder/purchase-orders`, (r) => {
    posted.push(r.request().postDataJSON());
    return r.fulfill({
      status: 201,
      json: {
        orders: [
          {
            id: "po1",
            status: "draft",
            supplier: { id: "cedar", name: "Cedar Supply Co." },
            lines: 2,
            total: "4191.00",
            url: `/o/${ORG}/purchases/orders/po1`,
          },
        ],
      },
    });
  });
  await page.route(`${API}/purchase-orders/po1/submit`, (r) => {
    submitted.push("po1");
    return r.fulfill({ json: { id: "po1", status: "awaiting_approval" } });
  });
  await page.goto(`/o/${ORG}/inventory/reorder`);
  await expect(page.getByRole("heading", { name: "Reorder suggestions", level: 1 })).toBeVisible();
  await expect(page.getByText("2 to reorder")).toBeVisible();
  await expect(page.getByText("30 → 36 (min. order 12)")).toBeVisible();
  await expect(page.getByText("EOQ not available yet — reorder qty used")).toBeVisible();
  await expectAccessible(page);
  const chair = page.locator("tr[data-rule=r1]");
  await chair.focus();
  await page.keyboard.press("Space");
  await expect(page.getByRole("button", { name: "Create draft PO (1 line)" })).toBeVisible();
  await page.keyboard.press("Space");
  await page.keyboard.press("p");
  const drawer = page.getByRole("dialog", { name: "1 draft PO created" });
  await expect(drawer.getByText("Draft PO · Cedar Supply Co. · 2 lines · 4191.00")).toBeVisible();
  expect(posted).toEqual([{ lines: [{ rule: "r1" }, { rule: "r2" }] }]);
  await expect(drawer.getByRole("link", { name: "Open" })).toHaveAttribute(
    "href",
    `/o/${ORG}/purchases/orders/po1`,
  );
  await drawer.getByRole("button", { name: "Submit for approval" }).click();
  await expect(drawer.getByRole("status")).toHaveText("Submitted for approval.");
  expect(submitted).toEqual(["po1"]);
});
