import { expect, test } from "@playwright/test";

import { schedule, UPCOMING } from "../src/payroll/schedules/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-02-T14 — Payroll settings › Pay schedules on a mocked API: the list, then "Add pay schedule"
 * whose preview shows the next 6 pay dates (Christmas moved to Thursday Dec 24), saved; axe clean.
 */
const ORG = "acme";

test("schedule settings: the preview shows the next 6 pay dates", async ({ page }) => {
  await mockCsrf(page);
  let created = false;
  await page.route(`**/api/v1/o/${ORG}/payroll/constants*`, (route) =>
    route.fulfill({ status: 404, json: { detail: "No tables." } }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/schedules/preview`, (route) =>
    route.fulfill({ json: schedule({ id: null, name: "Preview", upcoming: UPCOMING }) }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/schedules`, (route) => {
    if (route.request().method() === "POST") {
      created = true;
      return route.fulfill({ status: 201, json: schedule({ name: "Warehouse bi-weekly" }) });
    }
    return route.fulfill({
      json: {
        results: created ? [schedule(), schedule({ name: "Warehouse bi-weekly" })] : [schedule()],
      },
    });
  });
  await page.goto(`/o/${ORG}/payroll/settings`);
  const panel = page.locator("[data-pay-schedules]");
  await expect(panel.getByRole("heading", { name: "Pay schedules" })).toBeVisible();
  await expect(panel.getByRole("row", { name: /Bi-weekly staff/ })).toContainText(
    "December 11, 2026",
  );
  await panel.getByRole("button", { name: "Add pay schedule" }).click();
  const form = panel.getByRole("form", { name: "New pay schedule" });
  await form.getByLabel("Name").fill("Warehouse bi-weekly");
  await form.getByLabel("First day of a pay period").fill("2026-01-04");
  await form.getByLabel("Days from the end of the period to the pay date").fill("6");
  const preview = form.locator("[data-pay-date-preview]");
  await expect(preview.getByRole("heading", { name: "Next 6 pay dates" })).toBeVisible();
  await expect(preview.getByRole("listitem")).toHaveCount(6);
  await expect(preview.locator("[data-pay-date]").first()).toHaveAttribute(
    "data-pay-date",
    "2026-12-11",
  );
  await expect(preview).toContainText("Moved from December 25, 2026 (Christmas Day)");
  await expectAccessible(page);
  await form.getByRole("button", { name: "Save schedule" }).click();
  await expect(panel.getByRole("row", { name: /Warehouse bi-weekly/ })).toBeVisible();
});
