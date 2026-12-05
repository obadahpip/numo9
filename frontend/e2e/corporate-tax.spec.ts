import { expect, test, type Page } from "@playwright/test";

import { ORG, YEAR, computation, stale } from "../src/tax/corporate/fixtures";
import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * G-08-T15 — the corporate tax computation on a mocked API (server side:
 * backend/tests/test_corptax_api.py): the eight steps each link to their source, the input chips,
 * the estimate label, the out-of-date banner with Recompute and the loss to apply sent to compute.
 */
const API = `**/api/v1/o/${ORG}/tax/corporate/${YEAR}`;

async function mockComputation(page: Page, first: unknown = computation()) {
  await mockCsrf(page);
  const calls: { method: string; path: string; body: Record<string, unknown> | null }[] = [];
  await page.route(API, async (route) => {
    calls.push({ method: "GET", path: new URL(route.request().url()).pathname, body: null });
    await route.fulfill({ json: first });
  });
  await page.route(`${API}/compute`, async (route) => {
    calls.push({
      method: "POST",
      path: new URL(route.request().url()).pathname,
      body: jsonBody(route),
    });
    await route.fulfill({ json: computation() });
  });
  return calls;
}

test("each step links to its source", async ({ page }) => {
  await mockComputation(page);
  await page.goto(`/o/${ORG}/tax/corporate/${YEAR}`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Corporate tax — tax year ending 31 Dec 2026" }),
  ).toBeVisible();
  await expect(page.getByTestId("corporate-label")).toHaveText("Estimate for accountant review");
  const waterfall = page.getByTestId("corporate-waterfall");
  await expect(waterfall.getByRole("link", { name: "Profit and loss" })).toHaveAttribute(
    "href",
    `/o/${ORG}/reports/profit_and_loss?date_from=2026-01-01&date_to=2026-12-31&book=accounting`,
  );
  await expect(waterfall.getByRole("link", { name: "Schedule 1 reconciliation" })).toHaveCount(2);
  await expect(waterfall.getByRole("link", { name: "Journal 7" })).toBeVisible();
  await expect(waterfall.getByRole("link", { name: "Loss carry-forwards" })).toHaveAttribute(
    "href",
    `/o/${ORG}/tax/cca/${YEAR}`,
  );
  await expect(waterfall.getByRole("link", { name: "Rates" })).toHaveCount(2);
  await expect(page.getByTestId("corporate-taxable")).toHaveText("$170,000.00");
  await expect(page.getByTestId("corporate-step-6")).toHaveText("$4,583.01");
  await expect(page.getByTestId("corporate-balance")).toHaveText("$1,883.01");
  await expect(page.getByRole("button", { name: "CCPC: Yes" })).toBeVisible();
  await expectAccessible(page);
});

test("out of date: recompute; the loss to apply goes to compute", async ({ page }) => {
  const calls = await mockComputation(page, stale());
  await page.goto(`/o/${ORG}/tax/corporate/${YEAR}`);
  const banner = page.getByTestId("corporate-stale");
  await expect(banner).toContainText("Out of date — the books changed after version 1.");
  await banner.getByRole("button", { name: "Recompute" }).click();
  await expect(page.getByRole("status")).toContainText("Computed: version 1.");
  await page.getByLabel("Loss to apply").fill("500");
  await page.getByRole("button", { name: "Apply" }).click();
  expect(calls.filter((c) => c.method === "POST").map((c) => c.body)).toEqual([
    {},
    { loss_to_apply: "500.00" },
  ]);
});

test("confirm: the preview is the journal posted, attestation required (G-08-T16)", async ({
  page,
}) => {
  await mockCsrf(page);
  const { confirmed } = await import("../src/tax/corporate/fixtures");
  const sent: Record<string, unknown>[] = [];
  await page.route(API, (route) => route.fulfill({ json: computation() }));
  await page.route(`${API}/confirm`, async (route) => {
    sent.push(jsonBody(route));
    await route.fulfill({ status: 201, json: confirmed() });
  });
  await page.goto(`/o/${ORG}/tax/corporate/${YEAR}`);
  await page.getByRole("button", { name: "Confirm…" }).click();
  const dialog = page.getByRole("dialog", { name: "Confirm the 2026 corporate tax computation" });
  const preview = dialog.getByTestId("corporate-journal-preview");
  await expect(preview.locator("[data-account='7000']")).toContainText("$19,883.01");
  await expect(preview.locator("[data-account='2150']")).toContainText("$19,883.01");
  await expect(dialog.getByTestId("corporate-tax-book-unchanged")).toBeVisible();
  const post = dialog.getByRole("button", { name: "Confirm and post $19,883.01" });
  await expect(post).toBeDisabled();
  await dialog
    .getByRole("checkbox", { name: "I reviewed the computation and its inputs." })
    .click();
  await expectAccessible(page);
  await post.click();
  await expect(page.getByRole("status")).toContainText("Version 1 confirmed.");
  await expect(page.getByTestId("corporate-label")).toContainText("Confirmed by L. Tremblay");
  expect(sent).toEqual([{ version: 1, attested: true }]);
});
