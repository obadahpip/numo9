import { expect, test, type Page } from "@playwright/test";

import { FAILED, ORG, V1, detail, list, report } from "../src/assets/templates/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * I-04-T09 — the depreciation template importer on a mocked API: Upload · Map columns · Review;
 * row errors by row and column with "Download errors as XLSX" (the file is downloaded); the red
 * diff table when the worked example doesn't match; save a draft and publish the client furniture
 * template.
 */
const TEMPLATES = `**/api/v1/o/${ORG}/assets/templates`;

async function mockTemplates(page: Page, validated: unknown) {
  await mockCsrf(page);
  await page.route(TEMPLATES, (r) =>
    r.request().method() === "POST"
      ? r.fulfill({ status: 201, json: detail({ status: "draft" }) })
      : r.fulfill({ json: list() }),
  );
  await page.route(`${TEMPLATES}/validate`, (r) => r.fulfill({ json: validated }));
  await page.route(`${TEMPLATES}/${V1}/publish`, (r) => r.fulfill({ json: detail() }));
}

async function uploadAndReview(page: Page) {
  await page.goto(`/o/${ORG}/accounting/fixed-assets/templates/import`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Import a depreciation template" }),
  ).toBeVisible();
  await page.getByLabel("Template file (CSV or Excel)").setInputFiles({
    name: "client_furniture.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: Buffer.from("xlsx"),
  });
  await page.getByRole("button", { name: "Read the file" }).click();
  await expect(page.getByRole("heading", { name: "Step 2 of 3: Map columns" })).toBeVisible();
  await expect(page.getByLabel("Field for column Asset category")).toHaveValue("category");
  await page.getByRole("button", { name: "Review" }).click();
  await expect(page.getByRole("heading", { name: "Step 3 of 3: Review" })).toBeVisible();
}

test("client furniture template: review, save as draft, publish", async ({ page }) => {
  await mockTemplates(page, report());
  await uploadAndReview(page);
  await expect(page.getByText("2 classes are valid · 0 errors")).toBeVisible();
  await expect(page.getByText(/Worked example reproduced to the cent/)).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Save as draft version" }).click();
  await page.getByRole("button", { name: "Publish for 2026" }).click();
  await expect(page.getByText(/New assets of these categories now start/)).toBeVisible();
});

test("errors by row and column download as XLSX", async ({ page }) => {
  await mockTemplates(
    page,
    report({
      ok: false,
      publishable: false,
      rows: [],
      errors: [
        {
          sheet: "classes",
          row: 3,
          column: "Rate %",
          field: "rate",
          code: "assets.templates.rate",
          message: "Enter a rate above 0 % and up to 100 %.",
          value: "150",
        },
      ],
    }),
  );
  await page.route(`${TEMPLATES}/validate/errors.xlsx`, (r) =>
    r.fulfill({
      body: "xlsx",
      contentType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }),
  );
  await uploadAndReview(page);
  await expect(page.locator("[data-error-row='3']")).toContainText("Rate %");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download errors as XLSX" }).click();
  expect((await download).suggestedFilename()).toBe("template-errors.xlsx");
});

test("a worked example that doesn't match shows the diff and can't be published", async ({
  page,
}) => {
  await mockTemplates(page, report({ publishable: false, self_test: FAILED }));
  await uploadAndReview(page);
  await expect(
    page.getByText("The worked example doesn't match: publishing is blocked"),
  ).toBeVisible();
  await expect(page.locator("[data-diff-year='2027']")).toContainText("Differs");
});
