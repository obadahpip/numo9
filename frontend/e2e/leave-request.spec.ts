import { expect, test } from "@playwright/test";

import { MAYA, ORG, preview, request, VACATION_ID } from "../src/leave/fixtures";
import { workerPage, workerRow } from "../src/people/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockLeave } from "./leave-helpers";

/**
 * M-03-T12 acceptance (mocked leave API, clock fixed on 2026-12-21): the request modal shows the
 * live balance preview and the insufficient-balance warning when the request is more than the
 * balance — amber Check when the policy allows a negative balance (Submit enabled), red Fix
 * before continuing when it doesn't (Submit disabled).
 */
test("request modal: live balance preview and insufficient-balance warning", async ({ page }) => {
  let verdict: "check" | "fix" = "check";
  await mockLeave(page);
  await page.route(`**/api/v1/o/${ORG}/leave/requests/preview*`, (route) =>
    route.fulfill({
      json:
        verdict === "check"
          ? preview()
          : preview({
              verdict: "fix",
              code: "leave.request.balance",
              policy: { ...preview().policy, allow_negative: false, negative_limit_days: null },
            }),
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/workers?*`, (route) =>
    route.fulfill({ json: workerPage([workerRow({ id: MAYA })]) }),
  );
  let posted: unknown = null;
  await page.route(`**/api/v1/o/${ORG}/leave/requests`, (route) => {
    posted = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: request() });
  });
  await page.goto(`/o/${ORG}/people/leave`);
  await page.getByRole("button", { name: "Request leave" }).click();
  const dialog = page.getByRole("dialog", { name: "Request leave" });
  await dialog.getByLabel("Employee").selectOption(MAYA);
  await dialog.getByLabel("Type").selectOption(VACATION_ID);
  await dialog.getByLabel("First day").fill("2026-12-21");
  await dialog.getByLabel("Last day").fill("2027-01-01");
  await expect(dialog.getByText("Working days counted: 7")).toBeVisible();
  await expect(dialog.locator('[data-card="after"]')).toContainText("− 2 days");
  await expect(dialog.locator('[data-verdict="check"]')).toContainText(
    "Review: this request is 2 days more than the balance.",
  );
  await expect(dialog.getByRole("button", { name: "Submit" })).toBeEnabled();
  await expectAccessible(page);
  verdict = "fix";
  await dialog.getByLabel("Last day").fill("2026-12-31");
  await expect(dialog.locator('[data-verdict="fix"]')).toContainText("Fix before continuing");
  await expect(dialog.getByRole("button", { name: "Submit" })).toBeDisabled();
  verdict = "check";
  await dialog.getByLabel("Last day").fill("2027-01-01");
  await expect(dialog.locator('[data-verdict="check"]')).toBeVisible();
  await dialog.getByRole("button", { name: "Submit" }).click();
  await expect(
    page.getByText("Leave requested for Maya Chen: 7 days, sent for approval."),
  ).toBeVisible();
  expect(posted).toMatchObject({ worker: MAYA, policy: VACATION_ID, submit: true });
});
