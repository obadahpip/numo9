import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-12-T13 — compare and apply on a mocked API: the scenarios list (selection capped at 3, the
 * fourth disabled with the reason) → compare view (baseline + 3 scenarios, best Δ CM named) →
 * "Apply …" opens the editor with the apply step: explicit price list and effective date, preview
 * old → new (nothing written: the preview request says preview), warnings repeated, apply → result
 * with the audit-log link; axe on the compare view and the apply dialog.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const figures = (units: string, revenue: string, cm: string) => ({
  units, revenue, cogs: "0.00", variable_costs: "0.00", cm,
}); // prettier-ignore
const summary = (id: string, name: string, delta: string) => ({
  id, name, status: "draft", source: "manual", baseline: { from: "2026-10-01", to: "2026-10-31" },
  price_list: { id: "pl-retail", name: "Retail", currency: "CAD" }, currency: "CAD", notes: "",
  projected_on: "2026-12-05", applied: null, created_at: "2026-12-05T10:00:00Z", estimate: true,
  totals: { baseline: figures("16", "3480.00", "1225.80"),
    projected: figures("18", "3638.83", (1225.8 + Number(delta)).toFixed(2)), delta_cm: delta,
    delta_cm_pct: "1.0", lines: 2, warnings: 1 },
}); // prettier-ignore
const LIST = [
  summary("a", "Winter markdown", "-12.88"),
  summary("b", "Lamps clearance", "-178.51"),
  summary("c", "Price rise", "96.00"),
  summary("d", "Old test", "0.00"),
];
const line = {
  item: { id: "i-chair", code: "CH-100", name: "Oak dining chair", status: "active" },
  current_price: "120.00", change_type: "pct", change_value: "4", elasticity: "0",
  rounding: "none", expected_units: null, unit_cost: "60.000000",
  baseline: figures("14", "1680.00", "662.80"), projected: { ...figures("14", "1747.20", "723.00"),
  price: "124.80" }, delta_price: "4.80", delta_cm: "60.20", warnings: [],
}; // prettier-ignore
const applyRows = (applied: boolean, from: string) => [
  { item: { id: "i-chair", code: "CH-100", name: "Oak dining chair" },
    outcome: applied ? "changed" : "will_change", old_price: "120.00", new_price: "124.80",
    from, old_ends: "2027-01-03", until: null, reason: "", warnings: [] },
  { item: { id: "i-lamp", code: "LMP-30", name: "Brass floor lamp" },
    outcome: applied ? "new" : "will_add", old_price: null, new_price: "64.99", from,
    old_ends: null, until: null, reason: "", warnings: ["below_landed_cost"] },
]; // prettier-ignore

async function mockApi(page: Page, applies: { preview: boolean }[]): Promise<void> {
  await mockCsrf(page);
  await page.route(`${API}/inventory/price-scenarios`, (r) =>
    r.fulfill({ json: { results: LIST } }),
  );
  await page.route(`${API}/inventory/price-scenarios/compare?*`, (r) =>
    r.fulfill({
      json: { scenarios: [LIST[0], LIST[1], LIST[2]], best: "c",
        disclaimer: "Projections are estimates … They are not forecasts." },
    }),
  ); // prettier-ignore
  await page.route(`${API}/inventory/price-scenarios/c`, (r) =>
    r.fulfill({
      json: { ...summary("c", "Price rise", "96.00"), lines: [line],
        disclaimer: "Projections are estimates … They are not forecasts." },
    }),
  ); // prettier-ignore
  await page.route(`${API}/inventory/price-lists`, (r) =>
    r.fulfill({
      json: { results: [{ id: "pl-retail", name: "Retail", currency: "CAD", is_default: true }] },
    }),
  );
  await page.route(`${API}/inventory/price-scenarios/c/apply`, (r) => {
    const body = r.request().postDataJSON() as { preview: boolean; effective_from: string };
    applies.push(body);
    return r.fulfill({
      json: { applied: !body.preview, counts: { changed: 1, new: 1, skipped: 0, failed: 0 },
        rows: applyRows(!body.preview, body.effective_from),
        ...(body.preview ? {} : { audit_batch: "batch-1" }) },
    }); // prettier-ignore
  });
}

test("compare up to 3 scenarios, then preview and apply one", async ({ page }) => {
  const applies: { preview: boolean }[] = [];
  await mockApi(page, applies);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/o/${ORG}/inventory/pricing/scenarios`);
  for (const name of ["Winter markdown", "Lamps clearance", "Price rise"])
    await page.getByRole("checkbox", { name: `Compare ${name}` }).click();
  await expect(page.getByRole("checkbox", { name: "Compare Old test" })).toBeDisabled();
  await page.getByRole("button", { name: "Compare (3)" }).click();
  await expect(page).toHaveURL(/compare\?ids=a,b,c/);
  const table = page.getByTestId("compare-table");
  await expect(table.locator("th[data-column='c']")).toContainText("Highest contribution margin");
  await expect(table.locator("tr[data-row='delta-cm']")).toContainText("+$96.00");
  await expectAccessible(page);

  await page.getByRole("link", { name: "Apply Price rise…" }).click();
  const dialog = page.getByRole("dialog", { name: "Apply scenario to a price list" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Effective from").fill("2027-01-04");
  await expect(dialog.getByTestId("old-end")).toHaveText("Old prices end 2027-01-03.");
  await dialog.getByRole("button", { name: "Preview" }).click();
  const preview = dialog.getByTestId("apply-preview");
  await expect(preview.locator("tr[data-apply='CH-100']")).toContainText("$120.00");
  await expect(preview.locator("tr[data-apply='CH-100']")).toContainText("$124.80");
  await expect(preview.locator("tr[data-apply='LMP-30']")).toContainText("no price in this list");
  await expect(dialog.getByRole("note")).toContainText("guard-rail warnings");
  expect(applies).toEqual([
    { price_list: "pl-retail", effective_from: "2027-01-04", preview: true },
  ]);
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Apply 2 prices" }).click();
  await expect(dialog.getByTestId("apply-done")).toContainText("1 changed, 1 added");
  await expect(dialog.getByRole("link", { name: "Open the audit log" })).toHaveAttribute(
    "href",
    `/o/${ORG}/settings/audit-log?batch=batch-1`,
  );
});
