import { expect, test } from "@playwright/test";

/**
 * Synthetic golden path (S-04-T11), every 5 minutes against production: the dedicated smoke user
 * signs in → the organisation's dashboard loads → the trial balance runs. Read-only: nothing is
 * created or changed. The smoke user belongs only to the smoke organisation (T-05-T19), with a
 * read-only role and no 2FA requirement; its credentials come from the SOPS environment.
 */
const EMAIL = process.env.SYNTHETIC_EMAIL ?? "";
const PASSWORD = process.env.SYNTHETIC_PASSWORD ?? "";
const ORG = process.env.SYNTHETIC_ORG ?? "";

test.beforeAll(() => {
  if (!EMAIL || !PASSWORD || !ORG) {
    throw new Error("Set SYNTHETIC_EMAIL, SYNTHETIC_PASSWORD and SYNTHETIC_ORG.");
  }
});

test("golden path: sign in → dashboard → trial balance", async ({ page }) => {
  await test.step("sign in", async () => {
    await page.goto("/login");
    await page.getByLabel(/email/i).fill(EMAIL);
    await page.getByLabel(/password/i).fill(PASSWORD);
    await page.getByRole("button", { name: /sign in/i }).click();
    await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 15_000 });
  });

  await test.step("dashboard", async () => {
    const started = Date.now();
    await page.goto(`/o/${ORG}/home`);
    await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("alert")).toHaveCount(0);
    test
      .info()
      .annotations.push({ type: "dashboard_ms", description: String(Date.now() - started) });
  });

  await test.step("trial balance", async () => {
    const started = Date.now();
    await page.goto(`/o/${ORG}/reports/trial_balance`);
    const body = page.locator("[data-report-body]");
    await expect(body).toBeVisible({ timeout: 20_000 });
    await expect(body.getByRole("table").first()).toBeVisible();
    test.info().annotations.push({ type: "report_ms", description: String(Date.now() - started) });
  });
});
