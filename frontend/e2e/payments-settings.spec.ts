import { expect, test } from "@playwright/test";

import { gatewayState } from "../src/payments/fixtures";

import { expectAccessible } from "./auth-helpers";
import { harness, HARNESS_ORG } from "./payments-harness";

/**
 * P-01-T14 — Settings ▸ Payments on a mocked API (Stripe isn't reachable from CI): connect →
 * Stripe's embedded form is blocked here, so the screen offers Stripe's hosted page → "Stripe"
 * sends the owner back to /settings/payments?onboarding=done → the status is refreshed (active),
 * the steps move to "Choose methods", PAD is turned on, the accounts are shown; axe clean. This
 * proves Numo9's side of the flow; onboarding against Stripe's test mode itself needs live test
 * keys (phase plan §1.5) and is not claimed here.
 */
const ORG = HARNESS_ORG;
const BASE = `**/api/v1/o/${ORG}/payments`;

test("connect, hosted onboarding fallback, return active, choose PAD", async ({ page }) => {
  let state = gatewayState("none");
  let methods: string[] = [];
  await harness(page);
  await page.route(`${BASE}/gateway`, (route) => route.fulfill({ json: state }));
  await page.route(`${BASE}/gateway/connect`, (route) => {
    state = gatewayState("onboarding");
    return route.fulfill({ json: { ...state, client_secret: "accs_secret_test" } });
  });
  await page.route(`${BASE}/gateway/onboarding-link`, (route) =>
    route.fulfill({ json: { url: `/o/${ORG}/settings/payments?onboarding=done` } }),
  );
  await page.route(`${BASE}/gateway/refresh`, (route) => {
    state = gatewayState("active");
    return route.fulfill({ json: state });
  });
  await page.route(`${BASE}/gateway/methods`, (route) => {
    methods = (route.request().postDataJSON() as { methods: string[] }).methods;
    state = gatewayState("active");
    state.gateway!.methods = state.gateway!.methods.map((row) => ({
      ...row,
      enabled: methods.includes(row.method),
    }));
    return route.fulfill({ json: state });
  });

  await page.goto(`/o/${ORG}/settings/payments`);
  await expect(page.getByRole("heading", { name: "Online payments" })).toBeVisible();
  await expect(page.locator("[data-step='connect']")).toHaveAttribute("aria-current", "step");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Connect with Stripe" }).click();
  await expect(page.getByText("Business representative's date of birth")).toBeVisible();
  await expect(page.locator("[data-step='verify']")).toHaveAttribute("aria-current", "step");
  await expect(page.getByText(/Stripe's form couldn't load here/)).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: /Open Stripe's secure page instead/ }).click();
  await expect(page).toHaveURL(/onboarding=done/);
  await expect(page.locator("[data-payments-status='active']")).toBeVisible();
  await expect(page.locator("[data-step='methods']")).toHaveAttribute("aria-current", "step");
  await page.locator("[data-method='acss_debit']").getByRole("switch").click();
  await expect.poll(() => methods).toEqual(["card", "wallets", "acss_debit"]);
  await expect(page.getByText("1090 · Stripe Clearing")).toBeVisible();
  await expectAccessible(page);
});
