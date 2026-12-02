import { expect, test } from "@playwright/test";

import {
  ACCOUNT,
  API,
  ITEM,
  KIT,
  ORG,
  V1,
  V1_BODY,
  V2,
  line,
  mockBoms,
  mockItemBasics,
} from "./assembly-fixtures";
import { expectAccessible } from "./auth-helpers";

/**
 * H-08-T08 Bill of materials tab on a mocked API (wireframe H-08.1): the active version is
 * read-only with its component grid (gross quantity, unit and line cost from the roll-up), the
 * cost roll-up preview and the max-buildable indicator naming the limiting component (green for
 * one set, amber for ten); "New version" copies it into a draft that is edited (component added,
 * client checks, the server's cycle refusal with the path shown as returned, saved) and
 * activated. The rules themselves are tested on the real API in
 * backend/tests/test_inventory_assembly_api.py and test_inventory_bom_rules.py.
 */

test("BOM tab: active version, component grid, roll-up and max-buildable with the limiting component", async ({
  page,
}) => {
  await mockItemBasics(page);
  await mockBoms(page, () => [V1_BODY]);
  await page.route(`${API}/boms/${V1}`, (r) => r.fulfill({ json: V1_BODY }));
  await page.goto(`/o/${ORG}/inventory/items/${ITEM}/bom`);

  await expect(page.getByRole("link", { name: "Bill of materials" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByLabel("Version", { exact: true })).toHaveValue(V1);
  await expect(page.locator("[data-bom-version] option")).toHaveText([
    "v1 · from 2026-11-01 · Active",
  ]);
  await expect(page.getByText("Used by 14 builds, kept")).toBeVisible();
  await expect(page.locator("[data-bom-readonly]")).toContainText("never edited");
  const grid = page.getByRole("table", { name: "Components of version 1" });
  await expect(grid.locator("tbody tr")).toHaveCount(4);
  const stain = grid.locator("[data-bom-line='PT-500']");
  await expect(stain).toContainText("PT-500 Wood stain (batch)");
  await expect(stain.locator("[data-gross]")).toHaveText("0.255");
  await expect(stain.locator("[data-unit-cost]")).toHaveText("11.2");
  await expect(stain.locator("[data-line-cost]")).toHaveText("2.86");
  await expect(grid.locator("[data-bom-line='HW-12'] [data-gross]")).toHaveText("1.05");

  const rollup = page.locator("[data-bom-rollup]");
  await expect(rollup.locator("[data-rollup=components]")).toHaveText("450.32");
  await expect(rollup.locator("[data-rollup=labour]")).toHaveText("25.00");
  await expect(rollup.locator("[data-rollup=total]")).toHaveText("475.32");
  await expect(rollup).toContainText("1 × SET-5 Oak dining set at Main Warehouse");

  const indicator = page.locator("[data-max-buildable]");
  await expect(indicator).toHaveAttribute("data-max-buildable", "enough");
  await expect(indicator.locator("[data-max-title]")).toHaveText(
    "Can build up to 6 at Main Warehouse",
  );
  await expect(indicator.locator("[data-max-limiting]")).toHaveText(
    "Limited by CH-100 Oak dining chair (26 on hand)",
  );
  await expect(indicator.locator("[data-max-backorder]")).toHaveText(
    "Back-order allowed: HW-12 Hardware kit",
  );
  await expectAccessible(page);

  // Ten sets: the roll-up follows, the indicator turns amber (only 6 can be built).
  await rollup.getByLabel("Quantity").fill("10");
  await expect(rollup.locator("[data-rollup=total]")).toHaveText("4752.11");
  await expect(indicator).toHaveAttribute("data-max-buildable", "fewer");
  await expect(stain.locator("[data-line-cost]")).toHaveText("28.56");
});

test("New version: draft edited, client checks, cycle refused with the path, saved and activated", async ({
  page,
}) => {
  await mockItemBasics(page);
  let v2: Record<string, unknown> | null = null;
  await mockBoms(page, () => (v2 ? [V1_BODY, v2] : [V1_BODY]));
  await page.route(`${API}/boms/${V1}`, (r) => r.fulfill({ json: V1_BODY }));
  await page.route(`${API}/boms/${V1}/new-version`, (r) => {
    const body = r.request().postDataJSON() as { effective_from: string };
    v2 = {
      ...V1_BODY,
      id: V2,
      version: 2,
      status: "draft",
      builds: 0,
      effective_from: body.effective_from,
    };
    return r.fulfill({ status: 201, json: v2 });
  });
  const patches: Record<string, unknown>[] = [];
  await page.route(`${API}/boms/${V2}`, (r) => {
    if (r.request().method() !== "PATCH") return r.fulfill({ json: v2 });
    const body = r.request().postDataJSON() as Record<string, unknown>;
    patches.push(body);
    if (patches.length === 1)
      return r.fulfill({
        status: 400,
        json: {
          code: "inventory.bom.cycle",
          detail:
            "GL-1 Wood glue can't be a component of SET-5 Oak dining set: its bill leads back to it (SET-5 → GL-1 → SET-5).",
          field: "lines",
        },
      });
    v2 = {
      ...v2,
      lines: [...V1_BODY.lines.slice(0, 3), line("l4b", 3, KIT, "1", "6", "1.06")],
    };
    return r.fulfill({ json: v2 });
  });
  await page.route(`${API}/boms/${V2}/activate`, (r) => {
    v2 = { ...v2, status: "active" };
    return r.fulfill({ json: v2 });
  });

  await page.goto(`/o/${ORG}/inventory/items/${ITEM}/bom`);
  await page.getByRole("button", { name: "New version" }).click();
  await expect(page.locator("[data-bom-notice]")).toHaveText(
    "Draft v2 created from v1: edit it, then activate it.",
  );
  await expect(page.getByLabel("Version", { exact: true })).toHaveValue(V2);
  await expect(page.locator("[data-bom-status]")).toHaveText("Draft");
  const grid = page.getByRole("table", { name: "Components of version 2" });
  await expect(grid.getByRole("combobox", { name: "Component, line 1" })).toBeVisible();

  // Add GL-1: an empty quantity is caught before anything is sent.
  await page.getByRole("button", { name: "Add component" }).click();
  await grid.getByRole("combobox", { name: "Component, line 5" }).fill("GL-1");
  await page.getByRole("option", { name: /GL-1 Wood glue/ }).click();
  await grid.getByLabel("Qty per unit, line 5").fill("0");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator("[data-bom-problems]")).toHaveText(
    "Line 5: enter a quantity above zero (six decimals at most).",
  );
  expect(patches).toHaveLength(0);

  // The server refuses the cycle and names the path.
  await grid.getByLabel("Qty per unit, line 5").fill("0.5");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator("[data-bom-notice=danger]")).toContainText("(SET-5 → GL-1 → SET-5)");
  expect((patches[0]!.lines as unknown[])[4]).toEqual({
    component: "c-glue",
    qty: "0.5",
    scrap_pct: "0",
  });
  await expectAccessible(page);

  // Drop GL-1, raise the kit's scrap to 6 %, save, activate.
  await grid.getByRole("button", { name: "Remove line 5" }).click();
  await grid.getByLabel("Scrap %, line 4").fill("6");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator("[data-bom-notice]")).toHaveText("Draft saved.");
  expect(patches[1]).toMatchObject({ labour_cost: "25", absorption_account: ACCOUNT.id });
  expect((patches[1]!.lines as unknown[])[3]).toEqual({
    component: "c-kit",
    qty: "1",
    scrap_pct: "6",
  });
  await expect(grid.locator("[data-bom-line='HW-12'] [data-gross]")).toHaveText("1.06");
  await page.getByRole("button", { name: "Activate" }).click();
  await expect(page.locator("[data-bom-notice]")).toHaveText(
    /^Version 2 is active from \d{4}-\d{2}-\d{2}\.$/,
  );
  await expect(page.locator("[data-bom-status]")).toHaveText("Active");
  await expect(page.getByRole("button", { name: "New version" })).toBeVisible();
});

test("an item without a bill: start a draft; no active bill is grey", async ({ page }) => {
  await mockItemBasics(page);
  let made: Record<string, unknown> | null = null;
  await mockBoms(page, () => (made ? [made] : []));
  await page.route(`${API}/boms`, (r) => {
    const body = r.request().postDataJSON() as { item: string; effective_from: string };
    made = {
      ...V1_BODY,
      status: "draft",
      builds: 0,
      labour_cost: "0",
      absorption_account: null,
      effective_from: body.effective_from,
      lines: [],
    };
    expect(body.item).toBe(ITEM);
    return r.fulfill({ status: 201, json: made });
  });
  await page.route(`${API}/boms/${V1}`, (r) => r.fulfill({ json: made }));
  await page.goto(`/o/${ORG}/inventory/items/${ITEM}/bom`);
  await expect(page.getByText("SET-5 Oak dining set has no bill of materials yet.")).toBeVisible();
  await page.getByRole("button", { name: "Start a bill of materials" }).click();
  await expect(page.locator("[data-bom-status]")).toHaveText("Draft");
  await expect(page.getByText("No components yet.")).toBeVisible();
  const indicator = page.locator("[data-max-buildable]");
  await expect(indicator).toHaveAttribute("data-max-buildable", "noBill");
  await expect(indicator).toContainText("No active bill");
  await expectAccessible(page);
});
