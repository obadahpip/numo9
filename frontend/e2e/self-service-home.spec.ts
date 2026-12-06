import { expect, test } from "@playwright/test";

import { me, ORG } from "../src/selfservice/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockEntitlements } from "./entitlements-fixtures";
import { WITH_LEAVE } from "./leave-helpers";

/**
 * M-06-T06 acceptance (mocked self-service API): the employee's home shows the five cards —
 * Latest pay, Vacation balance, Documents, Submit claim, Timesheet — from one request, in under
 * 1.5 s, on a 360 px phone and on a desktop, with no axe violations.
 */
for (const viewport of [
  { width: 360, height: 780 },
  { width: 1280, height: 800 },
]) {
  test(`self-service home loads in < 1.5 s (${viewport.width} px)`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await mockEntitlements(page, ORG, WITH_LEAVE);
    const calls: string[] = [];
    await page.route(`**/api/v1/o/${ORG}/me`, (route) => {
      calls.push(route.request().url());
      return route.fulfill({ json: me() });
    });
    const started = Date.now();
    await page.goto(`/o/${ORG}/me`);
    await expect(page.getByRole("heading", { name: "Hi Maya" })).toBeVisible();
    for (const card of ["latest-pay", "vacation", "documents", "claim", "timesheet"])
      await expect(page.locator(`[data-card='${card}']`)).toBeVisible();
    expect(Date.now() - started).toBeLessThan(1500);
    expect(calls).toHaveLength(1);
    await expect(page.locator("[data-take-home]")).toHaveText("$1,698.42");
    await expectAccessible(page);
  });
}
