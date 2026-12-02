import { expect, test } from "@playwright/test";

import { CONTINUITY, ORG } from "../src/assets/depreciation/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * I-02-T13 — the fixed asset continuity report on a mocked API: roll-forward by asset type with
 * the assets on expand, the totals row and the GL strip; the PDF / XLSX exports are the K-01
 * engine's files for the same dates, and their totals are the screen's (the mocked XLSX export is
 * read back as the engine writes it: the report run's totals).
 */
const CONT = `**/api/v1/o/${ORG}/assets/continuity*`;
const REPORT = `**/api/v1/o/${ORG}/reports/fixed-asset-continuity/**`;

test("continuity: by type, assets on expand, ties to the GL, exports the same figures", async ({
  page,
}) => {
  await mockCsrf(page);
  const requested: string[] = [];
  await page.route(CONT, (r) => {
    requested.push(r.request().url());
    return r.fulfill({ json: CONTINUITY });
  });
  const exported: string[] = [];
  await page.route(REPORT, (r) => {
    exported.push(r.request().url());
    // The engine's export of the run (K-01): the same totals as the screen.
    const t = CONTINUITY.totals;
    const csv = `Total,${[t.opening_cost, t.additions, t.cost_disposals, t.closing_cost, t.opening_accum, t.charge, t.accum_disposals, t.closing_accum, t.nbv].join(",")}\n`;
    return r.fulfill({
      status: 200,
      headers: {
        "Content-Type": "text/csv",
        "Content-Disposition": 'attachment; filename="continuity.xlsx"',
      },
      body: csv,
    });
  });
  await page.goto(`/o/${ORG}/accounting/fixed-assets/continuity`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Fixed asset continuity" }),
  ).toBeVisible();
  const total = page.getByTestId("continuity-total");
  await expect(total).toContainText("$18,000.00");
  await expect(total).toContainText("$950.00");
  await expect(total).toContainText("$17,050.00");
  await expect(page.getByTestId("continuity-gl")).toContainText(
    "GL at 30 Nov 2026: cost $18,000.00 ✓ · accumulated $950.00 ✓",
  );
  await page.getByRole("button", { name: "Show the assets of Furniture and fixtures" }).click();
  await expect(page.getByTestId("continuity")).toContainText("FA-0002 Shelving");
  await expectAccessible(page);
  const pdf = page.getByRole("link", { name: "PDF" });
  await expect(pdf).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/reports/fixed-asset-continuity/export?date_from=2026-01-01&date_to=2026-11-30&file=pdf`,
  );
  // Fetch the XLSX link's file as the browser would (through the mocked engine endpoint).
  const href = await page.getByRole("link", { name: "XLSX" }).getAttribute("href");
  const text = await page.evaluate(async (url) => (await fetch(url ?? "")).text(), href);
  // Export totals = screen totals.
  for (const value of ["18000.00", "950.00", "17050.00", "550.00"]) expect(text).toContain(value);
  expect(exported.at(-1)).toContain("date_from=2026-01-01");
  expect(exported.at(-1)).toContain("date_to=2026-11-30");
  expect(exported.at(-1)).toContain("file=xlsx");
  expect(requested.length).toBeGreaterThan(0);
});
