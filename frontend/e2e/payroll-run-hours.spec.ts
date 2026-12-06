import { expect, test } from "@playwright/test";

import { draftRun, grid, importedGrid, RUN_ID } from "../src/payroll/runs/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-02-T16 — pay-run wizard step 2 on a mocked API: the hours & earnings grid; "Import approved
 * timesheets" brings Liam Roy's approved hours in (gap-51: 76.50, marked changed), the import
 * report names each employee; keyboard editing of hours then Ctrl+Z; axe clean.
 */
const ORG = "org-1";

test("step 2: approved timesheet hours are imported onto the draft run", async ({ page }) => {
  await mockCsrf(page);
  let imported = false;
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}/import-timesheets`, (route) => {
    imported = true;
    return route.fulfill({ json: importedGrid() });
  });
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}/lines`, (route) =>
    route.fulfill({ json: imported ? importedGrid() : grid() }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}`, (route) =>
    route.fulfill({ json: draftRun() }),
  );

  await page.goto(`/o/${ORG}/payroll/runs/${RUN_ID}?step=2`);
  const table = page.getByRole("grid", { name: "Hours and earnings of 3 employees" });
  const liam = table.getByRole("row", { name: /Liam Roy/ });
  await expect(liam).toContainText("80.00");
  await expectAccessible(page);

  await page.getByRole("button", { name: "Import approved timesheets" }).click();
  await expect(liam).toContainText("76.50");
  await expect(liam.locator("[data-changed]")).toContainText("changed");
  await expect(page.locator("[data-import-report]")).toContainText(
    "Liam Roy: 76.50 approved hours",
  );

  // Keyboard: Enter edits Liam's hours, Enter keeps them, Ctrl+Z undoes.
  await liam.locator("[data-changed]").click();
  await page.keyboard.press("Enter");
  const editor = page.getByRole("textbox", { name: "Hours for Liam Roy" });
  await editor.fill("70");
  await editor.press("Enter");
  await expect(page.getByText("1 change not saved")).toBeVisible();
  await page.keyboard.press("Control+z");
  await expect(page.getByText("1 change not saved")).toHaveCount(0);
  await expect(liam).toContainText("76.50");
});
