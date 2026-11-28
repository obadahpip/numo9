import { expect, test } from "@playwright/test";

import { BAD_JOURNAL, mockAging } from "./aging-fixtures";

/**
 * K-03-T10 — gap-54 on screen (the data side: backend/tests/test_report_k03_gaps.py): Xero has no
 * AR/AP control reconciliation. Numo9 runs it in the one report runner — a red card naming the
 * offending journal with its link, the same body exported as PDF, XLSX and CSV — and in French.
 */
test("gap-54: the control reconciliation names the journal and exports", async ({ page }) => {
  await mockAging(page, { difference: "75.00" });
  await page.goto("/o/acme/reports/ar-control-reconciliation?as_of=2026-06-30");
  const card = page.locator("[data-control-card='difference']");
  await expect(card.getByRole("heading")).toHaveText("Difference $75.00");
  await expect(card.getByRole("link", { name: /JE-000042/ })).toHaveAttribute(
    "href",
    `/o/acme/accounting/journals/${BAD_JOURNAL}`,
  );
  await page.getByText("Export").click();
  for (const [name, file] of [
    ["PDF (Letter)", "pdf"],
    ["Excel / Google Sheets (formulas for totals)", "xlsx"],
    ["CSV", "csv"],
  ] as const) {
    await expect(page.getByRole("link", { name })).toHaveAttribute(
      "href",
      `/api/v1/o/acme/reports/ar-control-reconciliation/export?as_of=2026-06-30&file=${file}`,
    );
  }
});

test("gap-54: the reconciliation card and aging settings in French", async ({
  browser,
  baseURL,
}) => {
  const context = await browser.newContext();
  await context.addCookies([{ name: "numo9_locale", value: "fr-CA", url: baseURL! }]);
  const page = await context.newPage();
  await mockAging(page, { difference: "75.00" });
  await page.goto("/o/acme/reports/ar-control-reconciliation");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  await expect(page.locator("[data-control-card]").getByRole("heading")).toHaveText(
    /^Écart de 75,00\s\$$/,
  );
  await page.goto("/o/acme/reports/aged-receivables-summary");
  await expect(page.getByText("Paramètres de classement chronologique")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Clients par ancienneté" })).toBeVisible();
  await context.close();
});
