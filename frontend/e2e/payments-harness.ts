import type { Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";

/**
 * P-01-T19 — the test-mode payments harness for Playwright: the fixture organisation's
 * entitlements with online payments, Stripe's published test instruments, and helpers shared by
 * the payments specs (settings, status card; P-02 pay page). On staging with Stripe test keys the
 * same values drive the real test-mode run (backend `manage.py seed_payments_harness`); in CI the
 * API is mocked because Stripe isn't reachable.
 */
export const HARNESS_ORG = "acme";

/** https://docs.stripe.com/testing — test values, not secrets. */
export const TEST_CARD = {
  number: "4242 4242 4242 4242",
  expiry: "12 / 34",
  cvc: "123",
  postal: "M5V 2T6",
};
export const TEST_CARD_3DS = "4000 0000 0000 3220";
export const TEST_CARD_DECLINED = "4000 0000 0000 0002";
export const TEST_PAD = { transit: "11000", institution: "000", account: "000123456789" };

export const PAYMENTS_ENTITLEMENTS = entitlements({
  features: [
    ...(entitlements().features as string[]),
    "accounting.online_payments.read",
    "accounting.online_payments.write",
  ],
});

/** CSRF + entitlements of the harness organisation; Stripe's own scripts are blocked (offline). */
export async function harness(page: Page, org: string = HARNESS_ORG): Promise<void> {
  await mockCsrf(page);
  await mockEntitlements(page, org, PAYMENTS_ENTITLEMENTS);
  await page.route("https://connect-js.stripe.com/**", (route) => route.abort());
  await page.route("https://js.stripe.com/**", (route) => route.abort());
}
