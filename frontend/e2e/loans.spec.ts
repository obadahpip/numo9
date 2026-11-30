import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * FN-01 loan screens on a mocked API: the loans list (T13 — status chips, balance, next payment,
 * rate, the teaching empty state, the locked panel without Finance) and the loan editor (T14 —
 * flow F4 steps 1–4). Rules are tested on the real API in backend/tests/test_finance_*.
 */
const ORG = "acme";
const CAR = "44444444-0000-4000-8000-000000000001";
const LOC = "44444444-0000-4000-8000-000000000002";
const RBC = "55555555-0000-4000-8000-000000000001";

const row = (over: Record<string, unknown> = {}) => ({
  id: CAR,
  label: "Vehicle loan — RBC Royal Bank",
  name: "",
  type: "vehicle",
  direction: "borrowed",
  contact: { id: RBC, name: "RBC Royal Bank" },
  reference: "VL-2026-0418",
  currency: "CAD",
  principal: "35000.00",
  nominal_annual_rate: "6.9900",
  rate_type: "fixed",
  payment_frequency: "monthly",
  term_months: 60,
  balance: "35000.00",
  next_payment_date: "2026-12-01",
  status: "active",
  is_revolving: false,
  is_existing: false,
  archived: false,
  updated_at: "2026-11-30T10:00:00Z",
  ...over,
});
const line = row({
  id: LOC,
  label: "Line of credit — TD Canada Trust",
  type: "line_of_credit",
  reference: "LOC-4821",
  nominal_annual_rate: "8.7000",
  balance: "12400.00",
  next_payment_date: null,
  status: "draft",
});

async function mockLoans(page: Page, results: unknown[] = [row(), line]) {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/views?*", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/o/acme/finance/loans?*", (r) => {
    const params = new URL(r.request().url()).searchParams;
    const statuses = (params.get("status") ?? "").split(",").filter(Boolean);
    let shown = results as { status: string }[];
    if (statuses.length) shown = shown.filter((l) => statuses.includes(l.status));
    return r.fulfill({
      json: {
        results: shown,
        count: shown.length,
        next_offset: null,
        status_counts: { draft: 1, active: 1, paid_off: 0, refinanced: 0, written_off: 0 },
      },
    });
  });
  await page.route("**/api/v1/o/acme/finance/loans", (r) =>
    r.request().method() === "GET"
      ? r.fulfill({
          json: {
            results,
            count: results.length,
            next_offset: null,
            status_counts: { draft: 1, active: 1, paid_off: 0, refinanced: 0, written_off: 0 },
          },
        })
      : r.fallback(),
  );
}

test("loans list: balance, next payment, rate and status chips", async ({ page }) => {
  await mockLoans(page);
  await page.goto(`/o/${ORG}/finance/loans`);
  await expect(page.getByRole("heading", { name: "Loans", level: 1 })).toBeVisible();
  const grid = page.getByRole("grid", { name: "Loans" });
  await expect(grid.getByText("Vehicle loan — RBC Royal Bank")).toBeVisible();
  await expect(grid.getByText("$35,000.00")).toBeVisible();
  await expect(grid.getByText("6.99 %")).toBeVisible();
  await expect(grid.getByText("No fixed payments")).toBeVisible();
  await page.getByRole("button", { name: "Draft (1)" }).click();
  await expect(grid.getByText("Vehicle loan — RBC Royal Bank")).toHaveCount(0);
  await expect(grid.getByText("Line of credit — TD Canada Trust")).toBeVisible();
  await expectAccessible(page);
});

test("loans list: the teaching empty state", async ({ page }) => {
  await mockLoans(page, []);
  await page.goto(`/o/${ORG}/finance/loans`);
  await expect(
    page.getByText(
      "Record a car, equipment or shareholder loan — Numo9 splits every payment into principal and interest for you.",
    ),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Add loan" }).first()).toBeVisible();
  await expectAccessible(page);
});

test("loans list: locked panel without the Finance product (never a redirect)", async ({
  page,
}) => {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/views?*", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/o/acme/finance/loans*", (r) =>
    r.fulfill({
      status: 402,
      json: {
        code: "entitlement.feature_not_in_package",
        detail: "Loans are part of Finance, which isn't in this organisation's package.",
        feature: "finance.loans.read",
        product: "finance",
        product_name: "Finance",
        packages: [{ code: "complete", name: "Complete" }],
      },
    }),
  );
  await page.goto(`/o/${ORG}/finance/loans`);
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/finance/loans$`));
  await expect(page.getByRole("grid")).toHaveCount(0);
  await expect(page.getByText(/Finance/).first()).toBeVisible();
  await expectAccessible(page);
});
