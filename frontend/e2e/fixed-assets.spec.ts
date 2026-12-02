import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { BILL, mockBillEditor, savedBill } from "./bills-fixtures";

/**
 * I-01 fixed-asset screens on a mocked API: the register (T16 — reconciliation strip 0.00 on the
 * fixture, tabs whose counts equal their lists), the asset form (T17 — the live schedule preview
 * follows a changed rate) and the bill's "Create asset" (T19 — only on asset-account lines).
 * Rules are tested on the real API in backend/tests/test_assets_*.
 */
const ORG = "acme";
const DESK = "66666666-0000-4000-8000-000000000001";
const LAPTOP = "66666666-0000-4000-8000-000000000002";
const FURNITURE = "77777777-0000-4000-8000-000000000001";

export const row = (over: Record<string, unknown> = {}) => ({
  id: DESK,
  number: "FA-0001",
  name: "Reception desk",
  asset_type: { id: FURNITURE, name: "Furniture and fixtures" },
  status: "registered",
  serial_number: "RD-2026",
  location: "Front office",
  purchase_date: "2026-07-01",
  in_service_date: "2026-07-01",
  cost: "10000.00",
  book_method: "sl",
  cca_class: { class_no: "8", rate: "20.00" },
  source: { kind: "" },
  updated_at: "2026-11-30T10:00:00Z",
  ...over,
});
const laptop = row({
  id: LAPTOP,
  number: "FA-0002",
  name: "Dell Latitude laptop",
  status: "draft",
  cost: "1899.00",
  cca_class: null,
});

export const reconciliation = {
  as_of: "2026-12-31",
  balanced: true,
  register_cost: "11899.00",
  gl_cost: "11899.00",
  register_accum: "0.00",
  gl_accum: "0.00",
  register_nbv: "11899.00",
  gl_nbv: "11899.00",
  difference: "0.00",
  rows: [],
};

export async function mockRegister(page: Page, results: unknown[] = [row(), laptop]) {
  await mockCsrf(page);
  const all = results as { status: string }[];
  const counts = {
    draft: all.filter((r) => r.status === "draft").length,
    registered: all.filter((r) => r.status === "registered").length,
    disposed: all.filter((r) => r.status === "disposed").length,
  };
  await page.route("**/api/v1/o/acme/views?*", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/o/acme/asset-types", (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: FURNITURE,
            name: "Furniture and fixtures",
            cost_account: { id: "a1", code: "1620", name: "Furniture and fixtures" },
            accum_dep_account: { id: "a2", code: "1621", name: "Accumulated amortization" },
            dep_expense_account: { id: "a3", code: "6500", name: "Amortization" },
            default_book_method: "sl",
            default_book_rate: null,
            default_useful_life_months: 120,
            default_cca_class_no: "8",
            template_key: "furniture",
            assets: all.length,
          },
        ],
      },
    }),
  );
  await page.route("**/api/v1/o/acme/assets/overview", (r) =>
    r.fulfill({
      json: {
        start_date: "2026-01-01",
        start_source: "fiscal_year",
        setup_required: false,
        status_counts: counts,
        empty: all.length === 0,
        asset_types: 1,
      },
    }),
  );
  await page.route("**/api/v1/o/acme/assets/reconciliation*", (r) =>
    r.fulfill({ json: reconciliation }),
  );
  const list = (url: string) => {
    const status = new URL(url).searchParams.get("status");
    const shown = status ? all.filter((r) => r.status === status) : all;
    return {
      results: shown,
      count: shown.length,
      next_offset: null,
      status_counts: counts,
      total_cost: "0.00",
    };
  };
  await page.route("**/api/v1/o/acme/assets?*", (r) =>
    r.fulfill({ json: list(r.request().url()) }),
  );
  await page.route("**/api/v1/o/acme/assets", (r) =>
    r.request().method() === "GET" ? r.fulfill({ json: list(r.request().url()) }) : r.fallback(),
  );
}

test("register: the strip shows 0.00 on the fixture and tab counts equal their lists", async ({
  page,
}) => {
  await mockRegister(page);
  await page.goto(`/o/${ORG}/accounting/fixed-assets`);
  await expect(page.getByRole("heading", { name: "Fixed assets", level: 1 })).toBeVisible();
  const strip = page.getByRole("region", { name: "Register and general ledger" });
  await expect(strip).toContainText("Difference $0.00");
  await expect(strip).toContainText("Ties to the ledger");
  const grid = page.getByRole("grid", { name: "Fixed assets" });
  await expect(grid.getByText("Reception desk")).toBeVisible();
  const tabs = page.getByRole("tablist", { name: "Asset status" });
  for (const [name, rows] of [
    ["Draft (1)", 1],
    ["Registered (1)", 1],
    ["All (2)", 2],
  ] as const) {
    await tabs.getByRole("tab", { name }).click();
    await expect(grid.locator("[data-asset-row]")).toHaveCount(rows);
  }
  await expectAccessible(page);
});

async function mockForm(page: Page) {
  await mockRegister(page);
  await page.route("**/api/v1/o/acme/cca-classes*", (r) =>
    r.fulfill({
      json: {
        results: [
          {
            id: 3,
            class_no: "8",
            description: "furniture, fixtures, most equipment",
            rate: "20.00",
            method: "db",
            rate_label: "20 % declining balance",
            label: "Class 8 — furniture, fixtures, most equipment · 20 % declining balance",
            half_year_rule: true,
            aii_eligible: true,
            immediate_expensing_eligible: true,
            cost_cap: null,
            effective_from: "1990-01-01",
            effective_to: null,
          },
        ],
      },
    }),
  );
  await page.route("**/api/v1/o/acme/assets/schedule-preview", async (r) => {
    const body = r.request().postDataJSON() as { book_rate?: string | null };
    const rate = Number(body.book_rate ?? 0);
    const years = ["2026", "2027", "2028", "2029", "2030"];
    await r.fulfill({
      json: {
        rows: years.map((year, index) => ({
          start: `${year}-01-01`,
          end: `${year}-12-31`,
          book_opening_nbv: null,
          book_charge: index === 0 ? (10000 * rate * 0.005).toFixed(2) : "0.00",
          book_closing_nbv: null,
          ucc_opening: null,
          cca: ["1000.00", "1800.00", "1440.00", "1152.00", "921.60"][index],
          ucc_closing: null,
        })),
        totals: { book_charge: "0.00", cca: "6313.60" },
        problems: {},
      },
    });
  });
}

test("asset form: changing the rate updates the preview in under 300 ms", async ({ page }) => {
  await mockForm(page);
  await page.goto(`/o/${ORG}/accounting/fixed-assets/new`);
  await page.getByLabel("Asset type").selectOption(FURNITURE);
  await page.getByLabel("Amortization method").selectOption("db");
  const rate = page.getByLabel("Rate (%)");
  await rate.fill("20");
  const preview = page.getByRole("region", { name: "Five-year schedule" });
  const firstYear = preview.locator("[data-preview-row='2026-12-31'] [data-book]");
  await expect(firstYear).toHaveText("$1,000.00");
  await expect(preview.locator("[data-preview-row='2027-12-31'] [data-cca]")).toHaveText(
    "$1,800.00",
  );
  const started = Date.now();
  await rate.fill("30");
  await expect(firstYear).toHaveText("$1,500.00", { timeout: 300 });
  expect(Date.now() - started).toBeLessThan(300);
  await expectAccessible(page);
});

test("bill: Create asset appears only on lines coded to a fixed-asset account", async ({
  page,
}) => {
  await mockBillEditor(page);
  const base = savedBill().lines[0]!;
  const posted = savedBill({
    number: "BILL-0007",
    status: "awaiting_payment",
    status_label: "Awaiting payment",
    lines: [
      base,
      {
        ...base,
        id: "l2",
        position: 1,
        description: "Boardroom table",
        account: { id: "fa", code: "1620", name: "Furniture and fixtures" },
        net: "2400.00",
        amount: "2400.00",
      },
    ],
  });
  await page.route(`**/api/v1/o/${ORG}/bills/${BILL}`, (r) => r.fulfill({ json: posted }));
  await page.route(`**/api/v1/o/${ORG}/assets/bill-links*`, (r) =>
    r.fulfill({
      json: {
        bill: BILL,
        posted: true,
        lines: [
          {
            line: "l1",
            position: 0,
            asset_account: false,
            asset_type: null,
            remaining: null,
            assets: [],
          },
          {
            line: "l2",
            position: 1,
            asset_account: true,
            asset_type: { id: FURNITURE, name: "Furniture and fixtures" },
            remaining: "2400.00",
            assets: [],
          },
        ],
      },
    }),
  );
  await page.goto(`/o/${ORG}/purchases/bills/${BILL}`);
  const panel = page.getByRole("region", { name: "Fixed assets on this bill" });
  await expect(panel).toBeVisible();
  await expect(panel.getByRole("button", { name: /^Create asset/ })).toHaveCount(1);
  await expect(panel.getByRole("button", { name: "Create asset from line 2" })).toBeEnabled();
  await expect(panel.getByText(/Tiles/)).toHaveCount(0);
});
