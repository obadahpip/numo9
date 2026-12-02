import { expect, test, type Page } from "@playwright/test";

import { BUDGET_ID, ORG, grid } from "../src/budgets/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * K-04 budgets on a mocked API: the budget grid is the shared LineGrid in constrained mode —
 * keyboard entry (type an amount, Enter moves down, Tab across months), the row total and the net
 * follow, Save sends the typed amounts (T06). Rules (unique cells, fill maths, round trip) are
 * tested on the real API in backend/tests/test_budgets_*.
 */
const BUDGET = `**/api/v1/o/${ORG}/budgets/${BUDGET_ID}`;

async function mockGrid(page: Page, saved: unknown[]) {
  await mockCsrf(page);
  await page.route(`${BUDGET}/grid`, (r) => {
    if (r.request().method() === "PUT") {
      saved.push(r.request().postDataJSON());
      return r.fulfill({ json: grid() });
    }
    return r.fulfill({ json: grid() });
  });
}

test("budget grid: keyboard entry works — type, Enter, Tab; totals follow; Save sends it (T06)", async ({
  page,
}) => {
  const saved: unknown[] = [];
  await mockGrid(page, saved);
  await page.goto(`/o/${ORG}/accounting/budgets/${BUDGET_ID}`);
  const jan1 = page.getByRole("textbox", { name: "Jan 2026, row 1" });
  await expect(jan1).toBeVisible();
  await expect(page.getByRole("button", { name: /Delete line/ })).toHaveCount(0);
  await jan1.click();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("12,500");
  await page.keyboard.press("Enter");
  const jan2 = page.getByRole("textbox", { name: "Jan 2026, row 2" });
  await expect(jan2).toBeFocused();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("500");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("textbox", { name: "Feb 2026, row 2" })).toBeFocused();
  await expect(page.locator('tr[data-line="1"]')).toContainText("$122,500.00");
  await expect(page.locator("tr[data-net]")).toContainText("$12,000.00");
  await page.getByRole("button", { name: "Save" }).click();
  await expect.poll(() => saved.length).toBe(1);
  const rows = (saved[0] as { rows: { amounts: string[] }[] }).rows;
  expect(rows[0]?.amounts[0]).toBe("12500.00");
  expect(rows[1]?.amounts[0]).toBe("500.00");
  await expectAccessible(page);
});

test("budget grid: an approved budget is read-only (T06)", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`${BUDGET}/grid`, (r) =>
    r.fulfill({
      json: grid({ status: "approved", status_label: "Approved", editable: false }),
    }),
  );
  await page.goto(`/o/${ORG}/accounting/budgets/${BUDGET_ID}`);
  await expect(page.getByRole("note")).toContainText("set it back to draft");
  await expect(page.getByRole("button", { name: "Save" })).toHaveCount(0);
});
