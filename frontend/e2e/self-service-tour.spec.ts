import { expect, test } from "@playwright/test";

import { me, ORG } from "../src/selfservice/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockEntitlements } from "./entitlements-fixtures";
import { WITH_LEAVE } from "./leave-helpers";

/**
 * M-06-T11 acceptance (mocked self-service API): the first-login tour opens on the self-service
 * home, can be dismissed, and is remembered — the next visit (the server now says it's done)
 * doesn't show it again.
 */
test("first-login tour is dismissible and remembered", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await mockEntitlements(page, ORG, WITH_LEAVE);
  let done = false;
  await page.route(`**/api/v1/o/${ORG}/me`, (route) =>
    route.fulfill({ json: me({ tour_completed: done }) }),
  );
  await page.route(`**/api/v1/o/${ORG}/me/tour`, (route) => {
    done = true;
    return route.fulfill({ json: { tour_completed: true } });
  });
  await page.goto(`/o/${ORG}/me`);
  const dialog = page.getByRole("dialog", { name: /Welcome to/ });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("status")).toHaveText("Step 1 of 4");
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Skip tour" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(done).toBe(true);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Hi Maya" })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
