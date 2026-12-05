import { expect, test } from "@playwright/test";

import { ORG, WORKER_ID } from "../src/people/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

/**
 * M-01-T12 acceptance (mocked workers API): the profile's tabs are navigable with Alt+1..9 and
 * an unsaved change is guarded when leaving the page.
 */
test("employee profile: Alt+1..9 tabs; unsaved-changes guard", async ({ page }) => {
  await mockWorkers(page);
  await page.goto(`/o/${ORG}/people/employees/${WORKER_ID}`);
  await expect(page.getByRole("heading", { name: "Maya Chen", level: 1 })).toBeVisible();
  const names = [
    "Overview",
    "Job & pay",
    "Tax",
    "Benefits",
    "Bank",
    "Leave",
    "Documents",
    "Pay history",
    "Audit",
  ];
  for (const [index, name] of names.entries()) {
    await page.keyboard.press(`Alt+${index + 1}`);
    await expect(page.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true");
  }
  await page.keyboard.press("Alt+1");
  await page.getByLabel("City").fill("Ottawa");
  await expect(page.getByText("Unsaved changes")).toBeVisible();
  await page.getByRole("link", { name: "Employees" }).first().click();
  await expect(page.getByRole("dialog", { name: "Leave without saving?" })).toBeVisible();
  await page.getByRole("button", { name: "Stay" }).click();
  await expect(page).toHaveURL(new RegExp(`/people/employees/${WORKER_ID}$`));
  await expectAccessible(page);
});
