import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

/** Q-01-T14 — For Accountants renders; its CTA opens the accountant funnel. */
test("For Accountants: free account, workspace, CTA → funnel", async ({ page }) => {
  await page.goto("/en/accountants");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Accountants never pay.");
  await expect(page.getByTestId("accountants-workspace").getByRole("listitem")).toHaveCount(4);
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
  await page
    .getByTestId("accountants-hero")
    .getByRole("link", { name: "Create my free practice" })
    .click();
  await expect(page).toHaveURL(/\/en\/start\/accountant$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Create your free account");
});
