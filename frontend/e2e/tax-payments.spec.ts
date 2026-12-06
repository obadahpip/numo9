import { expect, test, type Page } from "@playwright/test";

import { GST_ID, obligationList } from "../src/tax/payments/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * G-09-T28 … T31 — Tax payments on a mocked API (the rules are tested on the real API in
 * backend/tests/test_taxpayments_api.py): the list matching wireframe G-09.1 (route chip, tabs
 * with counts, filters and total, cards grouped by due date, amount-labelled buttons, refund
 * expected never payable).
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/tax-payments`;
const PAGE = `/o/${ORG}/tax/payments`;

export async function mockList(page: Page, body: unknown = obligationList()): Promise<void> {
  await mockCsrf(page);
  await page.route(`${API}/obligations/`, (route) => route.fulfill({ json: body }));
}

test("G-09-T28: list matches wireframe G-09.1", async ({ page }) => {
  await mockList(page);
  await page.goto(PAGE);
  await expect(page.getByRole("heading", { level: 1, name: "Tax payments" })).toBeVisible();
  await expect(page.getByText("Sent through Sandbox provider (stub)")).toBeVisible();
  await expect(page.getByRole("tab", { name: /Owing/ })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText("Total owing: $2,776.46")).toBeVisible();
  await expect(page.getByRole("heading", { level: 2 })).toHaveText([
    "Due July 31, 2026",
    "Due October 31, 2026",
    "Due November 15, 2026",
  ]);
  const card = page.locator(`[data-obligation="${GST_ID}"]`);
  await expect(card.getByRole("button", { name: "Pay $1,234.56" })).toBeVisible();
  await expect(page.getByText("Refund expected: $310.00")).toBeVisible();
  await page.getByLabel("Type").selectOption("payroll_remittance");
  await expect(page.getByText("Total owing: $1,541.90")).toBeVisible();
  await expectAccessible(page);
});
