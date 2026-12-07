import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";
import { fillAccount, mockCsrf, PENDING_VERIFY } from "./helpers";

/**
 * Q-01-T16 — organisation trial funnel (≤ 3 steps) from the pricing page, timed: pricing → sign-up
 * → verification link → the app's first screen in under 2 minutes; duplicate BN message.
 */
test("trial sign-up to first screen < 2 min", async ({ page }) => {
  test.setTimeout(150_000);
  await mockCsrf(page);
  const bodies: Record<string, string>[] = [];
  await page.route("**/_allauth/browser/v1/auth/signup", async (route) => {
    bodies.push(route.request().postDataJSON());
    await route.fulfill({ status: 401, json: PENDING_VERIFY });
  });
  await page.route("**/_allauth/browser/v1/auth/email/verify", (route) =>
    route.fulfill({
      status: 200,
      json: { status: 200, data: {}, meta: { is_authenticated: true } },
    }),
  );
  const started = Date.now();
  await page.goto("/en/pricing");
  await page.getByRole("link", { name: "Start free trial with Growth (sample)" }).click();
  await expect(page).toHaveURL(/\/en\/start\/trial\?package=growth&interval=month/);
  await fillAccount(page);
  await page.getByLabel("Business name").fill("Refined Interiors Inc.");
  await page.getByLabel("Province or territory").selectOption("QC");
  await page.getByLabel(/Business Number/).fill("123 456 782");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("radio", { name: /Growth \(sample\)/ })).toBeChecked();
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
  await page.getByRole("button", { name: "Start my trial" }).click();
  await expect(page.getByTestId("funnel-sent")).toBeVisible();
  expect(bodies[0]).toMatchObject({
    path: "organisation",
    organisation_name: "Refined Interiors Inc.",
    province: "QC",
    business_number: "123 456 782",
    package: "growth",
    interval: "month",
  });
  // the emailed link, then the app's first screen
  await page.goto("/verify/test-key");
  await page.getByRole("link", { name: "Continue to Numo9" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const seconds = (Date.now() - started) / 1000;
  test
    .info()
    .annotations.push({ type: "trial to first screen", description: `${seconds.toFixed(1)} s` });
  expect(seconds).toBeLessThan(120);
});

test("a BN that already had a trial: back to step 2 with the message", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/_allauth/browser/v1/auth/signup", (route) =>
    route.fulfill({
      status: 400,
      json: {
        status: 400,
        errors: [
          {
            param: "business_number",
            code: "trial_already_used",
            message:
              "A free trial was already used with this Business Number. Choose a package to start using Numo9 with this organisation.",
          },
        ],
      },
    }),
  );
  await page.goto("/en/start/trial");
  await fillAccount(page);
  await page.getByLabel("Business name").fill("Refined Interiors Inc.");
  await page.getByLabel("Province or territory").selectOption("ON");
  await page.getByLabel(/Business Number/).fill("123456782");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Start my trial" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("About your business");
  await expect(page.getByLabel(/Business Number/)).toHaveAttribute("aria-invalid", "true");
});
