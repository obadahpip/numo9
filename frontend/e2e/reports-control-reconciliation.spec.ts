import { expect, test } from "@playwright/test";

import { BAD_JOURNAL, mockAging } from "./aging-fixtures";
import { expectAccessible } from "./auth-helpers";

/**
 * K-03-T08 — the AR control reconciliation report: a green card when the control account equals
 * the open items; a red card with the difference and the offending journal, which links to the
 * journal.
 */
test("a reconciled control account shows the green card", async ({ page }) => {
  await mockAging(page, { difference: "0.00" });
  await page.goto("/o/acme/reports/ar-control-reconciliation");
  const card = page.locator("[data-control-card]");
  await expect(card).toHaveAttribute("data-control-card", "reconciled");
  await expect(card.getByRole("heading")).toHaveText(
    "✓ The control account agrees with the open items",
  );
  await expect(card.getByRole("link")).toHaveCount(0);
  await expectAccessible(page);
});

test("the red card links to the offending journal", async ({ page }) => {
  await mockAging(page, { difference: "75.00" });
  await page.goto("/o/acme/reports/ar-control-reconciliation");
  const card = page.locator("[data-control-card]");
  await expect(card).toHaveAttribute("data-control-card", "difference");
  await expect(card.getByRole("heading")).toHaveText("Difference $75.00");
  const link = card.getByRole("link", { name: /JE-000042 · 15 Jun 2026 · Year-end adjustment/ });
  await expect(link).toHaveAttribute("href", `/o/acme/accounting/journals/${BAD_JOURNAL}`);
  // The difference is the card's: no second red banner
  await expect(page.locator("[data-report-alert='reports.control.difference']")).toHaveCount(0);
  await expectAccessible(page);
});
