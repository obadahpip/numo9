import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * H-11-T13 — flow F2 with the EOQ engine on a mocked API: the formula-version banner, the EOQ /
 * safety stock / EOQ reorder point of a row, the ⓘ explainer (formula, version, inputs, result),
 * and one-click "Create PO" on a row → the draft PO's editor opens; axe on the page and the
 * explainer.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const EOQ_REF = {
  id: "f2", key: "inventory.eoq", version: 2, name: "Client EOQ", scope: "practice",
  owner: "Profitex", is_default: false, approved_at: "2026-11-12T15:00:00Z",
}; // prettier-ignore
const ROW = {
  rule: "r1", item: { id: "i1", code: "CH-100", name: "Oak dining chair", sku: null, base_unit: "ea" },
  location: { id: "main", code: "MAIN", name: "Main Warehouse" }, on_hand: "5", available: "5",
  on_order: "0", reorder_point: "20", reorder_qty: "48", max_level: null, alert_on: "on_hand",
  eoq: "244.95", eoq_status: "used", moq: "12", base_qty: "244.95", qty: "252", below: true,
  covered: false, supplier: { id: "cedar", name: "Cedar Supply Co." }, unit_cost: "18.5000",
  amount: "4662.00", eoq_message: "", safety_stock: "14.8", eoq_reorder_point: "44.39",
  formula_versions: { "inventory.eoq": EOQ_REF },
  explanation: {
    status: "ok", message: "", eoq: "244.95", safety_stock: "14.80", reorder_point: "44.39",
    qty: "252", moq: "12", inputs: {}, notes: [],
    formulas: [{ ...EOQ_REF, expression: "sqrt(2*D*S/H)", unit: "units/order", result: "244.95",
      inputs: [{ name: "D", label: "Annual demand", unit: "units/year", value: "1200" }] }],
  },
}; // prettier-ignore

test("F2 with EOQ: banner, explainer, one-click Create PO opens the draft", async ({ page }) => {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/inventory/reorder/suggestions**`, (r) =>
    r.fulfill({
      json: {
        count: 1,
        groups: [
          { supplier: { id: "cedar", name: "Cedar Supply Co." }, total: "4662.00", rows: [ROW] },
        ],
      },
    }),
  );
  await page.route(`${API}/inventory/locations**`, (r) =>
    r.fulfill({ json: { results: [], counts: { active: 0, archived: 0 } } }),
  );
  await page.route(`${API}/contacts**`, (r) =>
    r.fulfill({ json: { results: [], count: 0, next_offset: null, role_counts: {} } }),
  );
  await page.route(`${API}/inventory/reorder/purchase-orders`, (route) => {
    sent.push(jsonBody(route));
    return route.fulfill({
      status: 201,
      json: {
        orders: [
          { id: "po1", status: "draft", supplier: { id: "cedar", name: "Cedar Supply Co." },
            lines: 1, total: "4662.00", url: `/o/${ORG}/purchases/orders/po1` },
        ],
      },
    }); // prettier-ignore
  });
  await page.goto(`/o/${ORG}/inventory/reorder`);
  await expect(
    page.getByText("Using EOQ formula v2 — Profitex, approved 2026-11-12"),
  ).toBeVisible();
  const row = page.locator('tr[data-rule="r1"]');
  await expect(row.getByText("EOQ 244.95")).toBeVisible();
  await expect(row.locator("[data-safety-stock]")).toHaveText("14.8");
  await expect(row.locator("[data-eoq-rop]")).toHaveText("44.39");
  await expectAccessible(page);

  await row.getByRole("button", { name: "How CH-100 · Oak dining chair was calculated" }).click();
  const explainer = page.getByRole("dialog", { name: "EOQ of CH-100 · Oak dining chair" });
  await expect(explainer.getByText("Client EOQ — v2 (Profitex)")).toBeVisible();
  await expect(explainer.getByText("D = 1200 units/year — Annual demand")).toBeVisible();
  await expect(
    explainer.getByText("Suggested quantity 252 (rounded up to packs of 12)"),
  ).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");

  await row.getByRole("button", { name: "Create PO for CH-100 · Oak dining chair" }).click();
  await page.waitForURL(`**/o/${ORG}/purchases/orders/po1`);
  expect(sent).toEqual([{ lines: [{ rule: "r1" }] }]);
});
