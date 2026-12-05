import { expect, test, type Page } from "@playwright/test";

import {
  ORG,
  YEAR,
  balanceSheet,
  incomeStatement,
  stale,
} from "../src/reports/tax-statements/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * K-08-T12 — the tax-purpose statements on a mocked API (server side:
 * backend/tests/test_tax_statements_api.py): the tax view with the income-tax popover linking to
 * G-08, side by side with expandable explanation rows, the out-of-date banner, the balance sheet
 * with UCC and the loss carry-forward.
 */
const API = `**/api/v1/o/${ORG}/reports/tax-statements/*`;

async function mockStatements(page: Page, override?: unknown) {
  await mockCsrf(page);
  const views: string[] = [];
  await page.route(API, async (route) => {
    const url = new URL(route.request().url());
    const view = url.searchParams.get("view") ?? "tax";
    views.push(view);
    const side = view === "side_by_side" ? "side_by_side" : "tax";
    const body = url.pathname.endsWith("/bs") ? balanceSheet(side) : incomeStatement(side);
    await route.fulfill({ json: override ?? body });
  });
  return views;
}

test("tax view: income-tax line and its popover", async ({ page }) => {
  await mockStatements(page);
  await page.goto(`/o/${ORG}/reports/tax-statements/income-statement/${YEAR}`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Income statement for tax purposes" }),
  ).toBeVisible();
  await expect(page.getByTestId("row-net_income_for_tax")).toContainText("$178,500.00");
  await expect(page.getByTestId("row-income_tax")).toContainText("$19,883.01");
  await expect(page.getByRole("link", { name: "Export PDF" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/tax-statements/is/export?tax_year=${YEAR}&view=tax&file=pdf`,
  );
  await page.getByRole("button", { name: "How the income tax was computed" }).click();
  const popover = page.getByTestId("tax-popover");
  await expect(popover).toContainText("Confirmed · version 1");
  await expect(
    popover.getByRole("link", { name: "Open the corporate tax computation" }),
  ).toHaveAttribute("href", `/o/${ORG}/tax/corporate/${YEAR}`);
  await expectAccessible(page);
});

test("side by side: explanation rows open with their sentence", async ({ page }) => {
  const views = await mockStatements(page);
  await page.goto(`/o/${ORG}/reports/tax-statements/income-statement/${YEAR}`);
  await page.getByRole("button", { name: "Side by side" }).click();
  await expect(page).toHaveURL(/view=side_by_side/);
  const meals = page.getByTestId("row-account:6010");
  await expect(meals).toContainText("($1,500.00)");
  await meals.getByRole("button", { name: /Why 6010/ }).click();
  await expect(page.getByTestId("explain-account:6010-meals_entertainment")).toContainText(
    "Only half of meals and entertainment is deductible",
  );
  await expect(
    page.getByText("Every line reconciles: accounting + adjustments = tax."),
  ).toBeVisible();
  expect(views).toContain("side_by_side");
  await expectAccessible(page);
});

test("out of date banner links to recompute", async ({ page }) => {
  await mockStatements(page, stale());
  await page.goto(`/o/${ORG}/reports/tax-statements/income-statement/${YEAR}`);
  const banner = page.getByTestId("banner-tax_statements.stale");
  await expect(banner).toContainText("Out of date");
  await expect(banner.getByRole("link", { name: "Recompute in Corporate tax" })).toHaveAttribute(
    "href",
    `/o/${ORG}/tax/corporate/${YEAR}`,
  );
});

test("balance sheet: UCC, current tax payable and losses", async ({ page }) => {
  await mockStatements(page);
  await page.goto(`/o/${ORG}/reports/tax-statements/balance-sheet/${YEAR}`);
  await expect(page.getByTestId("row-current_tax_payable")).toContainText("$19,883.01");
  await expect(page.getByTestId("row-total:assets")).toContainText("$177,000.00");
  await expect(page.getByTestId("ucc-reconciliation")).toBeVisible();
  await expect(page.getByTestId("loss-carry-forward")).toContainText("2044");
  await expectAccessible(page);
});
