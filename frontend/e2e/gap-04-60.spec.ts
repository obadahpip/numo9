import { expect, test } from "@playwright/test";

import { mockDashboard, OWNER_DEFAULT } from "./org-dashboard-fixtures";

/**
 * K-05-T11 — the dashboard gaps on screen (the data side: backend/tests/test_org_dashboard_gaps.py):
 * - gap-04: no advertising or app-store widget anywhere (home or library); Bank & cash balances
 *   is on the default home;
 * - gap-60: zero renders as 0 — an empty cash chart's axis starts at $0 with real tick labels,
 *   never "—k"; empty figures read $0.00; the bank total follows the cash definition, petty cash
 *   included; and the home in French.
 */
const ADS = /upgrade|app store|marketplace|sponsored|advertisement|partner offer|try .* free/i;

test("gap-04: no ads, the bank widget is on the default home", async ({ page }) => {
  await mockDashboard(page);
  await page.goto("/o/acme/home");
  const grid = page.locator("[data-widget-grid]");
  await expect(grid.locator("[data-widget]").first()).toHaveAttribute("data-widget", "bank_cash");
  await expect(grid.locator("[data-widget]")).toHaveCount(OWNER_DEFAULT.length);
  await expect(page.locator("[data-widget='bank_cash']")).toHaveAttribute(
    "data-widget-state",
    "ready",
  );
  expect(await page.locator("main").innerText()).not.toMatch(ADS);
  await page.getByRole("button", { name: "Customise dashboard" }).click();
  await page.getByRole("button", { name: "Add widget" }).click();
  const library = page.getByRole("dialog", { name: "Widget library" });
  await expect(library.locator("[data-library-widget]")).toHaveCount(9);
  expect(await library.innerText()).not.toMatch(ADS);
});

test("gap-60: zero renders as $0, never —k; cash definition and petty cash", async ({ page }) => {
  await mockDashboard(page, { empty: true });
  await page.goto("/o/acme/home");
  const cash = page.locator("[data-widget='cash_in_out']");
  await expect(cash).toHaveAttribute("data-widget-state", "ready");
  const axis = await cash.locator("svg text").allTextContents();
  expect(axis).toContain("$0");
  expect(axis.join(" ")).not.toMatch(/—k|–k|-k/);
  await expect(cash.getByText("No money in or out in 6 months.")).toBeVisible();
  await expect(
    page.locator("[data-widget='pnl_snapshot']").getByText("$0.00").first(),
  ).toBeVisible();
  await expect(page.locator("[data-widget='bank_cash'] [data-total-cash]")).toContainText("$0.00");
  expect(await page.locator("main").innerText()).not.toMatch(/—k/);
});

test("gap-60: the bank total uses the cash definition, petty cash included", async ({ page }) => {
  await mockDashboard(page);
  await page.goto("/o/acme/home");
  const bank = page.locator("[data-widget='bank_cash']");
  await expect(bank.locator("[data-bank-account='1015']")).toContainText("Petty cash");
  await expect(bank.getByText("Cash counts: Chequing, Savings, Cash")).toBeVisible();
  await expect(bank.locator("[data-total-cash]")).toContainText("$17,425.99");
});

test("the home in French", async ({ browser, baseURL }) => {
  const context = await browser.newContext();
  await context.addCookies([{ name: "numo9_locale", value: "fr-CA", url: baseURL! }]);
  const page = await context.newPage();
  await mockDashboard(page);
  await page.goto("/o/acme/home");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  await expect(page.getByRole("heading", { name: "Accueil", level: 1 })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Personnaliser le tableau de bord" }),
  ).toBeVisible();
  await expect(
    page.locator("[data-widget='bank_cash']").getByText("Encaisse totale"),
  ).toBeVisible();
  await context.close();
});
