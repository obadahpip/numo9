import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-02-T11 unit catalogue on a mocked API: units grouped by dimension with in-use badges, the
 * dimension chips and search, adding a unit, and the in-use delete guard (409, H-02-T09) showing
 * the server's explanation. Rules are tested on the real API in
 * backend/tests/test_items_units_api.py.
 */
const ORG = "acme";
const IN_USE =
  "Box can't be deleted: 18 items and 41 document lines use it. Choose another unit on those items first; documents keep the unit they were entered in. You can still rename it.";

const unit = (
  code: string,
  name: string,
  dimension: string,
  over: Record<string, unknown> = {},
) => ({
  id: `unit-${code}`,
  code,
  name,
  name_i18n: { "en-ca": name },
  dimension,
  is_system: true,
  position: 0,
  aliases: [],
  in_use: { items: 0, lines: 0 },
  conversions: [],
  ...over,
});

const UNITS = [
  unit("ea", "Each", "count", { in_use: { items: 212, lines: 640 } }),
  unit("box", "Box", "count", { in_use: { items: 18, lines: 41 } }),
  unit("case", "Case", "count", { in_use: { items: 6, lines: 12 } }),
  unit("kg", "Kilogram", "mass", { conversions: ["1 kg = 1000 g"] }),
  unit("g", "Gram", "mass", { conversions: ["1 kg = 1000 g"] }),
  unit("L", "Litre", "volume"),
  unit("h", "Hour", "time"),
];

async function mockUnits(page: Page) {
  await mockCsrf(page);
  const units = [...UNITS];
  await page.route("**/api/v1/o/acme/inventory/units", async (r) => {
    if (r.request().method() === "POST") {
      const made = unit("plt", "Pallet", "count", { is_system: false });
      units.push(made);
      return r.fulfill({ status: 201, json: made });
    }
    return r.fulfill({ json: { results: units, counts: {} } });
  });
  await page.route("**/api/v1/o/acme/inventory/units/unit-box", (r) =>
    r.fulfill({ status: 409, json: { code: "inventory.unit.in_use", detail: IN_USE } }),
  );
}

test("unit catalogue: dimensions, in-use badges, chips and search", async ({ page }) => {
  await mockUnits(page);
  await page.goto(`/o/${ORG}/inventory/units`);
  await expect(page.getByRole("heading", { name: "Units of measure", level: 1 })).toBeVisible();
  const count = page.getByRole("region", { name: "Count" });
  await expect(count.getByRole("row", { name: /box/ }).getByText("18 items")).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Mass" }).getByText("1 kg = 1000 g").first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Mass 2" }).click();
  await expect(count).toHaveCount(0);
  await page.getByRole("button", { name: "All 7" }).click();
  await page.getByRole("searchbox", { name: "Search units" }).fill("hour");
  await expect(page.getByRole("region", { name: "Time" })).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(1);
  await expectAccessible(page);
});

test("unit catalogue: add a unit, and a unit in use can't be deleted", async ({ page }) => {
  await mockUnits(page);
  await page.goto(`/o/${ORG}/inventory/units`);
  await page.getByRole("button", { name: "Add unit" }).click();
  await page.getByLabel("Code").fill("plt");
  await page.getByLabel("Name", { exact: true }).fill("Pallet");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("status")).toHaveText("plt saved.");
  await expect(page.getByRole("region", { name: "Count" }).getByText("Pallet")).toBeVisible();
  await page.getByRole("button", { name: "Delete box" }).click();
  await expect(page.getByRole("alert")).toHaveText(IN_USE);
});
