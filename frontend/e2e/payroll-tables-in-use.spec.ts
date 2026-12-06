import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-12-T15 — Payroll settings, "Tables in use" panel on a mocked API: the July 2026 edition for
 * every jurisdiction on a pay date after 1 July, January (to June 30) before it; axe clean.
 * Fixtures in the API's shape (backend/numo9/payroll/editions_api.py OrgEditionsView).
 */
const ORG = "acme";
const NAMES: [string, string][] = [
  ["FED", "Federal"],
  ["AB", "Alberta"],
  ["BC", "British Columbia"],
  ["MB", "Manitoba"],
  ["NB", "New Brunswick"],
  ["NL", "Newfoundland and Labrador"],
  ["NS", "Nova Scotia"],
  ["NT", "Northwest Territories"],
  ["NU", "Nunavut"],
  ["ON", "Ontario"],
  ["PE", "Prince Edward Island"],
  ["QC", "Quebec"],
  ["SK", "Saskatchewan"],
  ["YT", "Yukon"],
];
const january = {
  id: "jan",
  name: "T4127 January 2026",
  tax_year: 2026,
  effective_from: "2026-01-01",
  effective_until: "2026-07-01",
  status: "superseded",
  status_label: "Superseded",
};
const july = {
  ...january,
  id: "jul",
  name: "T4127 July 2026",
  effective_from: "2026-07-01",
  effective_until: null,
  status: "active",
  status_label: "Active",
};

function tables(date: string) {
  const current = date >= "2026-07-01" ? july : january;
  return {
    date,
    in_use: NAMES.map(([jurisdiction, jurisdiction_label]) => ({
      jurisdiction,
      jurisdiction_label,
      edition: current,
    })),
    editions: [
      { ...july, in_use: current === july },
      { ...january, in_use: current === january },
    ],
  };
}

test("tables in use: July edition after 1 July, January before", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/payroll/constants*`, (route) =>
    route.fulfill({
      status: 400,
      json: { pay_date: ["Not needed here."], code: "payroll.edition.none" },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/editions*`, (route) => {
    const date = new URL(route.request().url()).searchParams.get("date") ?? "2026-07-17";
    return route.fulfill({ json: tables(date) });
  });
  await page.goto(`/o/${ORG}/payroll/settings`);
  const panel = page.locator("[data-payroll-tables-in-use]");
  await expect(panel.getByRole("heading", { name: "Tables in use" })).toBeVisible();
  await panel.getByLabel("Pay date").fill("2026-07-17");
  await expect(panel.locator('[data-jurisdiction="QC"]')).toContainText("T4127 July 2026");
  await expect(panel.locator('[data-jurisdiction="FED"]')).toContainText("July 1, 2026");
  await panel.getByLabel("Pay date").fill("2026-06-30");
  await expect(panel.locator('[data-jurisdiction="ON"]')).toContainText("T4127 January 2026");
  await expect(panel.locator('[data-jurisdiction="ON"]')).toContainText("June 30, 2026");
  await expect(panel.getByText("Applies from July 1, 2026")).toBeVisible();
  await expectAccessible(page);
});
