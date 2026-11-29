import { expect, test } from "@playwright/test";

import { expectAccessible } from "./auth-helpers";
import { mockDashboard } from "./org-dashboard-fixtures";

/**
 * K-05-T09 — the bank & cash widget: petty cash is listed (and counted in total cash, the
 * organisation's cash definition); a negative balance is red, in parentheses, with a warning
 * icon and text linking to the exception; the statement balance shows beside the ledger one.
 */
test("petty cash is included and a negative balance links to the exception", async ({ page }) => {
  await mockDashboard(page);
  await page.goto("/o/acme/home");
  const widget = page.locator("[data-widget='bank_cash']");
  await expect(widget).toHaveAttribute("data-widget-state", "ready");
  const petty = widget.locator("[data-bank-account='1015']");
  await expect(petty).toContainText("Petty cash");
  await expect(petty.locator("[data-balance]")).toHaveText("($994.17)");
  await expect(petty).toHaveAttribute("data-negative", "true");
  const link = petty.getByRole("link", { name: "Negative balance — see the exception" });
  await expect(link).toHaveAttribute(
    "href",
    "/o/acme/accounting/assurance?rule=NEG_CASH&account=1015",
  );
  await expect(widget.locator("[data-bank-account='1000']")).toContainText("Statement $18,100.00");
  await expect(widget.locator("[data-bank-account='2100']")).toContainText("Not in cash");
  await expect(widget.locator("[data-total-cash]")).toContainText("$17,425.99");
  await expect(widget.getByText("Cash counts: Chequing, Savings, Cash")).toBeVisible();
  await expectAccessible(page);
});

test("no bank account: $0.00 and Add bank account", async ({ page }) => {
  await mockDashboard(page, { empty: true });
  await page.goto("/o/acme/home");
  const widget = page.locator("[data-widget='bank_cash']");
  await expect(widget.getByRole("link", { name: "Add bank account" })).toHaveAttribute(
    "href",
    "/o/acme/banking",
  );
  await expect(widget.locator("[data-total-cash]")).toContainText("$0.00");
});
