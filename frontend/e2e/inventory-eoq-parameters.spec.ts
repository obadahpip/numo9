import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * H-11-T12 — EOQ parameters grid on a mocked API: bulk edit with a client validation message
 * (holding cost 0) and the server's refusal under the cell, a saved change, "Derive from history"
 * for a selected item; axe on the page.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory`;
const chair = { id: "i1", code: "CH-100", name: "Oak chair", sku: null, base_unit: "ea" };
const lamp = { id: "i2", code: "LMP-30", name: "Brass lamp", sku: null, base_unit: "ea" };
const base = {
  location: null, demand_source: "manual", demand_sigma: null, ordering_cost: null,
  holding_mode: "percent", holding_cost: null, service_level: null, safety_stock: null,
  lead_time_days: null, derived_at: null, derivation: {}, supplier_lead_time: null,
}; // prettier-ignore
const GRID = {
  count: 2,
  results: [
    { ...base, id: "p1", item: chair, annual_demand: "1200", ordering_cost: "50",
      holding_mode: "amount", holding_cost: "2", supplier_lead_time: 9 },
    { ...base, id: null, item: lamp, annual_demand: null },
  ],
  settings: { default_lead_time_days: 14, default_service_level: "95",
    default_ordering_cost: "40", default_holding_pct: "25", derive_window: 365,
    auto_draft: false, digest_enabled: true },
}; // prettier-ignore

async function mockPage(page: Page) {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/eoq-parameters**`, (route) => {
    const url = route.request().url();
    const method = route.request().method();
    if (method === "GET") return route.fulfill({ json: GRID });
    const body = jsonBody(route);
    sent.push(body);
    if (url.endsWith("/derive"))
      return route.fulfill({
        json: { count: 1, results: [{ ...base, id: "p2", item: lamp, annual_demand: "299.9935",
          demand_source: "derived" }] },
      }); // prettier-ignore
    const rows = body.rows as { service_level?: string }[];
    if (rows.some((r) => r.service_level === "99.995"))
      return route.fulfill({
        status: 400,
        json: { code: "inventory.eoq.service_level", detail: "Between 50 and 99.99 %.",
          errors: [{ row: 0, field: "service_level", code: "inventory.eoq.service_level",
            detail: "Enter a service level between 50 and 99.99 %." }] },
      }); // prettier-ignore
    return route.fulfill({ json: { results: [{ ...GRID.results[0], annual_demand: "1500" }] } });
  });
  return sent;
}

test("EOQ parameters: validate, refuse, save, derive", async ({ page }) => {
  const sent = await mockPage(page);
  await page.goto(`/o/${ORG}/inventory/eoq`);
  await expect(page.getByRole("heading", { name: "EOQ parameters", level: 1 })).toBeVisible();
  await expectAccessible(page);

  const holding = page.getByLabel("Holding cost (H) of CH-100 · Oak chair, All locations");
  await holding.fill("0");
  await expect(
    page.getByText("The holding cost must be above 0: the EOQ divides by it."),
  ).toBeVisible();
  await holding.fill("2");
  const service = page.getByLabel("Service level % of CH-100 · Oak chair, All locations");
  await service.fill("99.995");
  await page.getByRole("button", { name: "Save changes (1)" }).click();
  await expect(page.getByRole("alert")).toHaveText("Fix the highlighted cells: nothing was saved.");
  await expect(page.getByText("Enter a service level between 50 and 99.99 %.")).toBeVisible();

  await service.fill("97.5");
  await page.getByLabel("Annual demand (D) of CH-100 · Oak chair, All locations").fill("1500");
  await page.getByRole("button", { name: "Save changes (1)" }).click();
  await expect(page.getByRole("status")).toHaveText("Saved 1 row.");

  await page.getByLabel("Select LMP-30 · Brass lamp").click();
  await page.getByRole("button", { name: "Derive from history (1)" }).click();
  await expect(page.getByRole("status")).toHaveText("Derived 1 item from sales history.");
  await expect(
    page.getByLabel("Annual demand (D) of LMP-30 · Brass lamp, All locations"),
  ).toHaveValue("299.9935");
  expect(sent.at(-1)).toEqual({ items: ["i2"], location: null });
});
