import { expect, test } from "@playwright/test";

import { ORG, V1, V2, list, version } from "../src/assets/templates/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * I-04-T10 — the depreciation template versions screen on a mocked API: which version is active
 * for which tax year (the Active badge), publishing a draft moves the badge, compare two
 * versions, and apply a published version to existing assets after its preview.
 */
const TEMPLATES = `**/api/v1/o/${ORG}/assets/templates`;

test("active badge per tax year, publish moves it", async ({ page }) => {
  await mockCsrf(page);
  let body: unknown = list();
  await page.route(TEMPLATES, (r) => r.fulfill({ json: body }));
  await page.route(`${TEMPLATES}/${V2}/publish`, async (r) => {
    body = list({
      results: [
        version({ id: V2, number: 2, label: "v2 · 2027", tax_year: 2027, active: true }),
        version(),
      ],
      active: [
        { tax_year: 2027, organisation: V2, practice: null },
        { tax_year: 2026, organisation: V1, practice: null },
      ],
    });
    await r.fulfill({ json: version({ id: V2 }) });
  });
  await page.goto(`/o/${ORG}/accounting/fixed-assets/templates`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Depreciation templates" }),
  ).toBeVisible();
  await expect(page.locator(`[data-version='${V1}']`)).toHaveAttribute("data-active", "yes");
  await expect(page.locator(`[data-version='${V2}']`)).toHaveAttribute("data-active", "no");
  await expectAccessible(page);
  await page.locator(`[data-version='${V2}']`).getByRole("button", { name: "Publish" }).click();
  await expect(page.locator(`[data-version='${V2}']`)).toHaveAttribute("data-active", "yes");
  await expect(page.locator("[data-active-year='2027']")).toContainText("organisation v2 · 2027");
});

test("compare two versions and apply one to existing assets", async ({ page }) => {
  await mockCsrf(page);
  await page.route(TEMPLATES, (r) => r.fulfill({ json: list() }));
  await page.route(`${TEMPLATES}/${V1}/compare*`, (r) =>
    r.fulfill({
      json: {
        left: version(),
        right: version({ id: V2, label: "v2 · 2027" }),
        rows: [
          {
            category: "furniture",
            left: { book_method: "db", rate: "20.00", life_months: null, cca_class_no: "8" },
            right: { book_method: "db", rate: "30.00", life_months: null, cca_class_no: "8" },
            changed: ["rate"],
            status: "changed",
          },
        ],
      },
    }),
  );
  await page.route(`${TEMPLATES}/${V1}/apply-preview`, (r) =>
    r.fulfill({
      json: {
        count: 1,
        lines: [
          {
            asset_id: "a1",
            number: "FA-0001",
            name: "Reception desk",
            asset_type: "Furniture and fixtures",
            category: "furniture",
            before: {
              book_method: "sl",
              book_rate: null,
              useful_life_months: 84,
              convention: "full_month",
            },
            after: {
              book_method: "db",
              book_rate: "20.00",
              useful_life_months: null,
              convention: "full_month",
            },
            changed: ["book_method"],
          },
        ],
      },
    }),
  );
  let applied = 0;
  await page.route(`${TEMPLATES}/${V1}/apply`, async (r) => {
    applied += 1;
    await r.fulfill({ status: 202, json: { job: { id: "j1", status: "queued" } } });
  });
  await page.goto(`/o/${ORG}/accounting/fixed-assets/templates`);
  await page.getByLabel("Compare Organisation v1 · 2026").check();
  await page.getByLabel("Compare Organisation v2 · 2027").check();
  await page.getByRole("button", { name: "Compare the two versions" }).click();
  await expect(page.locator("[data-compare='furniture']")).toContainText("Changed");
  await page
    .locator(`[data-version='${V1}']`)
    .getByRole("button", { name: /Apply to existing/ })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("FA-0001 · Reception desk");
  expect(applied).toBe(0);
  await dialog.getByRole("button", { name: "Apply to 1 asset" }).click();
  await expect(page.getByText(/Applying in the background/)).toBeVisible();
  expect(applied).toBe(1);
});
