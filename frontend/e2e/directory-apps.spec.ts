import { expect, test } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

/**
 * W-02-T24 — the accountant directory's "Numo9 apps" filter and column: filtering
 * "Numo9 Commerce" lists the organisations with Commerce installed.
 */
const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";
const ROWS = [
  {
    id: "11111111-1111-4111-8111-111111111111",
    name: "Spruce Shop",
    status: "paid",
    apps: ["commerce"],
  },
  { id: "22222222-2222-4222-8222-222222222222", name: "Birch Books", status: "paid", apps: [] },
];

test("filter returns the organisations with Commerce installed", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/api/v1/practice/views**", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/practice/orgs?*", (r) => {
    const url = new URL(r.request().url());
    const commerce = url.searchParams.getAll("app").includes("commerce");
    const results = commerce ? ROWS.filter((row) => row.apps.includes("commerce")) : ROWS;
    return r.fulfill({
      json: {
        practice: { id: PRACTICE, name: "Abuodeh CPA" },
        count: results.length,
        total: 2,
        page: 1,
        page_size: 2000,
        pages: 1,
        columns: [],
        results,
        facets: { app: [{ value: "commerce", label: "Numo9 Commerce", count: 1 }] },
      },
    });
  });
  await page.goto(`/p/${PRACTICE}/directory`);
  await expect(page.getByText("Birch Books")).toBeVisible();
  await page.getByRole("button", { name: /^Filters/ }).click();
  await page
    .getByRole("group", { name: "Numo9 apps installed" })
    .getByRole("checkbox", { name: /Numo9 Commerce/ })
    .click();
  await expect(page.getByText("Birch Books")).toHaveCount(0);
  await expect(page.getByText("Spruce Shop")).toBeVisible();
});
