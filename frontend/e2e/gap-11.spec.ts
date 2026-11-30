import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements, WITHOUT_ACCOUNTING } from "./entitlements-fixtures";

/**
 * R-01-T11 — gap-11 (xero_teardown §2.3: no multi-currency on the plan, CAD only). In Numo9
 * multi-currency is part of the Accounting product: on Starter (Accounting only) Settings →
 * Currencies opens, a currency is turned on and a rate entered for a day; without Accounting the
 * section shows the explicit package prompt at its own URL. Backend half:
 * backend/tests/test_currencies_gap11.py.
 */
const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
const API = `**/api/v1/o/${ORG}`;

const LATEST = {
  rate: "1.3684",
  from: "USD",
  to: "CAD",
  date: "2026-11-03",
  rate_date: "2026-11-03",
  source: "feed",
  provider: "boc",
  is_fallback: false,
  label: "1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026)",
};

async function mockCurrencies(page: Page) {
  let enabled = false;
  let entered = false;
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/currencies**`, (route) => {
    if (route.request().method() === "POST") {
      sent.push(jsonBody(route));
      enabled = true;
      return route.fulfill({
        status: 201,
        json: {
          code: "USD",
          name: "US Dollar",
          decimals: 2,
          is_enabled: true,
          latest_rate: LATEST,
        },
      });
    }
    return route.fulfill({
      json: {
        base_currency: "CAD",
        base_locked: true,
        first_posting_date: "2026-01-15",
        results: enabled
          ? [{ code: "USD", name: "US Dollar", decimals: 2, is_enabled: true, latest_rate: LATEST }]
          : [],
        available: [
          { code: "CAD", name: "Canadian Dollar", decimals: 2 },
          { code: "EUR", name: "Euro", decimals: 2 },
          { code: "USD", name: "US Dollar", decimals: 2 },
        ],
      },
    });
  });
  await page.route(`${API}/exchange-rates**`, (route) => {
    if (route.request().method() === "POST") {
      sent.push(jsonBody(route));
      entered = true;
      return route.fulfill({
        status: 201,
        json: {
          id: "r-1",
          date: "2026-11-03",
          from: "USD",
          to: "CAD",
          rate: "1.36",
          source: "manual",
          reason: "Bank statement",
          created_at: "2026-11-03T20:00:00Z",
        },
      });
    }
    return route.fulfill({
      json: {
        currency: "USD",
        to: "CAD",
        date_from: "2026-08-05",
        date_to: "2026-11-03",
        results: [
          {
            date: "2026-11-03",
            feed_rate: "1.3684",
            override: entered
              ? {
                  id: "r-1",
                  date: "2026-11-03",
                  from: "USD",
                  to: "CAD",
                  rate: "1.36",
                  source: "manual",
                  reason: "Bank statement",
                  created_at: "2026-11-03T20:00:00Z",
                }
              : null,
            rate: entered ? "1.36" : "1.3684",
          },
        ],
      },
    });
  });
  return sent;
}

test.use({ viewport: { width: 1280, height: 1000 } });

test.beforeEach(async ({ page }) => {
  await mockCsrf(page);
});

test("@gap-11 multi-currency works on the Accounting-only package", async ({ page }) => {
  await mockEntitlements(page, ORG, entitlements({ package: "starter" }));
  const sent = await mockCurrencies(page);
  await page.goto(`/o/${ORG}/settings/currencies`);
  await expect(page.getByRole("heading", { level: 1, name: "Currencies" })).toBeVisible();
  await expect(page.locator('[data-feature-state="gated"]')).toHaveCount(0);
  await expect(page.getByText("No foreign currencies yet")).toBeVisible();

  await page.getByLabel("Currency to turn on").fill("USD");
  await page.getByRole("option", { name: "USD — US Dollar" }).click();
  await page.getByRole("button", { name: "Turn on" }).click();
  const table = page.getByRole("table", { name: "Foreign currencies" });
  await expect(table.getByText(LATEST.label)).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("button", { name: "Enter a rate" }).click();
  const dialog = page.getByRole("dialog", { name: "Enter the USD rate for a day" });
  await dialog.getByLabel("Date").fill("2026-11-03");
  await dialog.getByLabel("1 USD = ? CAD").fill("1.36");
  await dialog.getByLabel("Reason").fill("Bank statement");
  await dialog.getByRole("button", { name: "Save rate" }).click();
  await expect(dialog).toBeHidden();
  const days = page.getByRole("table", { name: "USD to CAD rates by day" });
  await expect(days.getByText("Entered")).toBeVisible();
  expect(sent).toEqual([
    { code: "USD" },
    { currency: "USD", to: "CAD", date: "2026-11-03", rate: "1.36", reason: "Bank statement" },
  ]);
});

test("@gap-11 without Accounting the section names the product, at its own URL", async ({
  page,
}) => {
  await mockEntitlements(page, ORG, entitlements(WITHOUT_ACCOUNTING));
  await mockCurrencies(page);
  const response = await page.goto(`/o/${ORG}/settings/currencies`);
  expect(response?.request().redirectedFrom()).toBeNull();
  const panel = page.locator('[data-explain="gated"]');
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("heading")).toHaveText(
    "Accounting isn't in this organisation's package",
  );
  expect(new URL(page.url()).pathname).toBe(`/o/${ORG}/settings/currencies`);
});
