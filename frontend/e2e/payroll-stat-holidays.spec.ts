import { expect, test } from "@playwright/test";

import { calendar, panel } from "../src/holidays/fixtures";
import { draftRun, grid, RUN_ID } from "../src/payroll/runs/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-13-T11 — on a mocked API: the pay-run wizard's step 2 shows "Statutory holidays in this
 * period" listing the eligible employees with the formula from the rule data, the one not
 * eligible with the reason, the salaried one "In salary", the amber Review note; "Open holiday
 * calendar" opens the editor with Boxing Day's observed day off and the organisation holiday;
 * axe clean on both.
 */
const ORG = "org-1";

test("step 2: the panel lists eligible employees; the calendar editor opens", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}/stat-holidays`, (route) =>
    route.fulfill({ json: panel({ run: RUN_ID }) }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}/lines`, (route) =>
    route.fulfill({ json: grid() }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}`, (route) =>
    route.fulfill({ json: draftRun() }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/holidays?**`, (route) =>
    route.fulfill({ json: calendar() }),
  );

  await page.goto(`/o/${ORG}/payroll/runs/${RUN_ID}?step=2`);
  const panelRegion = page.getByRole("region", { name: "Statutory holidays in this period" });
  await expect(panelRegion).toContainText("1 holiday · 2 eligible");
  await expect(panelRegion.getByRole("row", { name: /Priya Nair/ })).toContainText("✓ Eligible");
  await expect(panelRegion.getByRole("row", { name: /Priya Nair/ })).toContainText(
    "3,600.00 ÷ 20 = 180.00",
  );
  await expect(panelRegion.getByRole("row", { name: /Arjun Mehta/ })).toContainText(
    "✕ Not eligible",
  );
  await expect(panelRegion.getByRole("row", { name: /Omar Haddad/ })).toContainText("In salary");
  await expect(panelRegion).toContainText("Review: the stat-pay rule of ON");
  await expectAccessible(page);

  await panelRegion.getByRole("link", { name: "Open holiday calendar" }).click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/payroll/settings/holidays`));
  await expect(page.getByRole("row", { name: /Boxing Day/ })).toContainText("December 28, 2026");
  await expect(page.getByRole("row", { name: /Civic Holiday/ })).toContainText("★ Organisation");
  await expectAccessible(page);
});
