import { expect, test, type Page } from "@playwright/test";

import { cards } from "../src/payments/fixtures";

import { mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";

/**
 * P-01-T15 — the online-payments status card on the Sales overview in its five states (wireframe
 * 603): not connected, onboarding, active, restricted, unreachable (gap-05: Stripe down → the
 * card still renders Numo9's figures with the reason). Screenshots are the visual-regression
 * baseline (frontend has no Storybook; components are snapshotted with Playwright @visual).
 */
const ORG = "acme";
const STATES = ["not_connected", "onboarding", "active", "restricted", "unreachable"] as const;
const WITH_PAYMENTS = entitlements({
  features: [
    ...(entitlements().features as string[]),
    "accounting.online_payments.read",
    "accounting.online_payments.write",
  ],
});

async function mockSales(page: Page, state: (typeof STATES)[number]) {
  await mockCsrf(page);
  await mockEntitlements(page, ORG, WITH_PAYMENTS);
  await page.route(`**/api/v1/o/${ORG}/sales/overview*`, (route) => {
    const section = new URL(route.request().url()).searchParams.get("section");
    const body =
      section === "tiles"
        ? { as_of: "2026-12-06", tiles: [] }
        : section === "aging"
          ? { as_of: "2026-12-06", aging: [] }
          : section === "quotes"
            ? { as_of: "2026-12-06", quotes: [] }
            : { as_of: "2026-12-06", top_customers: [] };
    return route.fulfill({ json: body });
  });
  await page.route(`**/api/v1/o/${ORG}/payments/health`, (route) =>
    route.fulfill({ json: cards[state] }),
  );
}

for (const state of STATES) {
  test(`the card renders the ${state} state`, async ({ page }) => {
    await mockSales(page, state);
    await page.goto(`/o/${ORG}/sales`);
    const card = page.locator("[data-card='online-payments']");
    await expect(card).toHaveAttribute("data-card-state", state);
  });
}

test.describe("@visual online-payments card (P-01-T15)", () => {
  test.use({ viewport: { width: 1280, height: 800 } });
  for (const state of STATES) {
    test(state, async ({ page }) => {
      await page.clock.setFixedTime(new Date("2026-12-06T10:46:00-05:00"));
      await mockSales(page, state);
      await page.goto(`/o/${ORG}/sales`);
      const card = page.locator("[data-card='online-payments']");
      await expect(card).toHaveAttribute("data-card-state", state);
      await page.evaluate(() => document.fonts.ready);
      await expect(card).toHaveScreenshot(`online-payments-${state}.png`);
    });
  }
});
