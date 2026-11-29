import { expect, test } from "@playwright/test";

import { CEDAR, MAPLE, mockAging } from "./aging-fixtures";
import { expectAccessible } from "./auth-helpers";

/**
 * K-03-T07 — the aged receivables summary shows a bucket bar per customer, each customer's
 * statement is one click away, and the customers chosen get their statements queued in one bulk
 * action (exactly the chosen ones, as at the report's date).
 */
test("bulk statements are queued for the selected contacts", async ({ page }) => {
  const state = await mockAging(page);
  await page.goto("/o/acme/reports/aged-receivables-summary");
  const section = page.locator("[data-aging-contacts]");
  await expect(
    section.getByRole("img", { name: /Cedar Supply Co\.: \$983\.50 by age/ }),
  ).toBeVisible();
  // Cedar's bar: current and 1–30 only; Maple's: one segment
  await expect(section.locator(`[data-aging-contact='${CEDAR}'] [data-bucket]`)).toHaveCount(2);
  await expect(section.locator(`[data-aging-contact='${MAPLE}'] [data-bucket]`)).toHaveCount(1);
  await expect(
    section.getByRole("link", { name: "Statement for Maple Hardware Ltd" }),
  ).toHaveAttribute("href", `/o/acme/contacts/${MAPLE}?tab=statements`);

  const send = section.getByRole("button", { name: /Send statements/ });
  await expect(send).toBeDisabled();
  await section.getByRole("checkbox", { name: "Select Maple Hardware Ltd" }).click();
  await expect(send).toHaveText("Send statements (1)");
  await send.click();
  await expect(section.getByRole("status")).toHaveText("A statement is queued for sending.");
  expect(state.sent).toEqual([{ contacts: [MAPLE], as_of: "2026-06-30" }]);

  await section.getByRole("checkbox", { name: "Select all" }).click();
  await section.getByRole("button", { name: "Send statements (2)" }).click();
  await expect(section.getByRole("status")).toHaveText("2 statements are queued for sending.");
  expect(state.sent.at(-1)).toEqual({ contacts: [CEDAR, MAPLE], as_of: "2026-06-30" });
  await expectAccessible(page);
});
