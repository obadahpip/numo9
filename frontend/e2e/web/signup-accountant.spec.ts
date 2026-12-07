import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";
import { fillAccount, mockCsrf, PENDING_VERIFY } from "./helpers";

/** Q-01-T15 — accountant funnel ≤ 3 steps: account → practice + province → verify email. */
test("accountant funnel completes in three steps with one sign-up request", async ({ page }) => {
  await mockCsrf(page);
  const bodies: unknown[] = [];
  await page.route("**/_allauth/browser/v1/auth/signup", async (route) => {
    bodies.push(route.request().postDataJSON());
    await route.fulfill({ status: 401, json: PENDING_VERIFY });
  });
  await page.goto("/en/start/accountant");
  await fillAccount(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("About your practice");
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await page.getByLabel("Practice name").fill("Maple Leaf CPA");
  await page.getByLabel("Province or territory").selectOption("ON");
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
  await page.getByRole("button", { name: "Create my practice" }).click();
  await expect(page.getByTestId("funnel-sent")).toContainText("dana@mapleleafcpa.ca");
  expect(bodies).toHaveLength(1);
  expect(bodies[0]).toMatchObject({
    path: "accountant",
    practice_name: "Maple Leaf CPA",
    province: "ON",
    email: "dana@mapleleafcpa.ca",
  });
  await expect(page.getByRole("listitem").filter({ hasText: "Verify" })).toHaveAttribute(
    "aria-current",
    "step",
  );
});
