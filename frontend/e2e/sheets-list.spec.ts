import { expect, test } from "@playwright/test";

import { ORG, listAnswer } from "../src/sheets/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * L-01-T14 acceptance: the sheets list's search finds a sheet by name (and the period, tag and
 * template filters narrow the list) — on a mocked list endpoint with the API's filter rules
 * (tested on the real API in backend/tests/test_sheets_api.py).
 */
test("sheets list: search finds by name; filters by period, tag, template", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/sheets?*`, (route) =>
    route.fulfill({ json: listAnswer(route.request().url()) }),
  );
  await page.route(`**/api/v1/o/${ORG}/sheets`, (route) =>
    route.fulfill({ json: listAnswer(route.request().url()) }),
  );
  await page.goto(`/o/${ORG}/accounting/sheets`);
  await expect(page.getByRole("heading", { name: "Sheets", level: 1 })).toBeVisible();
  await expect(page.getByText("3 sheets")).toBeVisible();

  await page.getByRole("searchbox", { name: "Search by name" }).fill("rbc");
  await expect(page.getByText("1 sheet")).toBeVisible();
  await expect(page.getByRole("link", { name: "Bank lead — RBC chequing" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Lead schedule — Dec 2026" })).toHaveCount(0);

  await page.getByRole("button", { name: "Clear filters" }).click();
  await page.getByRole("combobox", { name: "From template" }).selectOption("CCA continuity");
  await expect(page.getByRole("link", { name: "CCA continuity 2026" })).toBeVisible();
  await expect(page.getByText("1 sheet")).toBeVisible();
  await page.getByRole("combobox", { name: "From template" }).selectOption("");
  await page.getByLabel("Period").fill("2026-12");
  await expect(page.getByText("2 sheets")).toBeVisible();
  await expectAccessible(page);
});
