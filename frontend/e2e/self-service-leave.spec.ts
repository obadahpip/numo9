import { expect, test } from "@playwright/test";

import { balance, POLICIES, preview, request, VACATION_ID } from "../src/leave/fixtures";
import { me, ORG } from "../src/selfservice/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockEntitlements } from "./entitlements-fixtures";
import { WITH_LEAVE } from "./leave-helpers";

/**
 * M-06-T09 acceptance (mocked self-service API): an employee requests time off from their
 * phone with the M-03 request modal — no employee picker — and the request is submitted to
 * /me/leave/requests, then listed as pending.
 */
test("employee submits a leave request from self-service (360 px)", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await mockEntitlements(page, ORG, WITH_LEAVE);
  let filed: Record<string, unknown> | null = null;
  const submitted = request({ status: "submitted" });
  await page.route(`**/api/v1/o/${ORG}/me`, (route) => route.fulfill({ json: me() }));
  await page.route(`**/api/v1/o/${ORG}/me/leave`, (route) =>
    route.fulfill({
      json: {
        as_of: "2026-12-06",
        policies: POLICIES,
        balances: [balance({ available: "7.5" })],
        requests: filed ? [submitted] : [],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/me/leave/preview*`, (route) =>
    route.fulfill({ json: preview() }),
  );
  await page.route(`**/api/v1/o/${ORG}/me/leave/requests`, (route) => {
    filed = route.request().postDataJSON() as Record<string, unknown>;
    return route.fulfill({ status: 201, json: submitted });
  });
  await page.goto(`/o/${ORG}/me/leave`);
  await expect(page.getByText("7.5 days available")).toBeVisible();
  await page.getByRole("button", { name: "Request time off" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Employee")).toHaveCount(0);
  await dialog.getByLabel("Type").selectOption(VACATION_ID);
  await dialog.getByLabel("First day").fill("2026-12-28");
  await dialog.getByLabel("Last day").fill("2026-12-31");
  await dialog.getByRole("button", { name: /Submit/ }).click();
  await expect(page.getByText("Your request was sent for approval.")).toBeVisible();
  expect(filed).toMatchObject({ policy: VACATION_ID, start_date: "2026-12-28", submit: true });
  await expect(page.locator("[data-request-row='submitted']")).toBeVisible();
  await expectAccessible(page);
});
