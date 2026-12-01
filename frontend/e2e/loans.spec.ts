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

const detail = {
  ...row({ status: "draft", balance: "0.00" }),
  compounding: "monthly",
  amortisation_months: null,
  payment_type: "blended",
  payment_amount: null,
  balloon_amount: null,
  disbursement_date: null,
  first_payment_date: "2026-12-01",
  roll_to_business_day: false,
  rate_change_basis: "next_period",
  security_note: "",
  daily_balance_basis: false,
  loan_account: { id: "a-2701", code: "2701", name: "Vehicle loan — RBC Royal Bank" },
  interest_account: { id: "a-6050", code: "6050", name: "Interest expense" },
  accrued_interest_account: null,
  bank_account: { id: "a-1010", code: "1010", name: "Chequing account" },
  terms_locked: false,
  allowed_statuses: ["active"],
  disbursement: { entry: null, linked: false, account: null },
  opening: {
    balance: null,
    as_of: null,
    next_payment_date: null,
    remaining_payments: null,
    source: "",
    entry: null,
  },
  fees: [],
  financed_asset: null,
  assets_available: false,
  documents_count: 0,
};

const preview = {
  needs_confirmation: true,
  accounts: [
    {
      role: "loan",
      action: "create",
      code: "2701",
      name: "Vehicle loan — RBC Royal Bank",
      gifi: "3140",
      subtype: "non_current_liability",
      parent_code: "2700",
      account: null,
    },
    {
      role: "interest",
      action: "existing",
      code: "6050",
      name: "Interest expense",
      gifi: "8710",
      subtype: "operating_expense",
      parent_code: "",
      account: "a-6050",
    },
  ],
};

test("loan editor: register a car loan (F4 steps 1–4)", async ({ page }) => {
  await mockLoans(page);
  await page.route("**/api/v1/o/acme/contacts?*", (r) =>
    r.fulfill({
      json: {
        results: [{ id: RBC, display_name: "RBC Royal Bank", legal_name: "", email: "" }],
        count: 1,
        next_offset: null,
      },
    }),
  );
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({
      json: {
        results: [{ id: "a-1010", code: "1010", name: "Chequing account", is_bank: true }],
        count: 1,
      },
    }),
  );
  await page.route("**/api/v1/o/acme/finance/loans/account-preview", (r) =>
    r.fulfill({ json: preview }),
  );
  let sent: Record<string, unknown> = {};
  await page.route("**/api/v1/o/acme/finance/loans", async (r) => {
    if (r.request().method() !== "POST") return r.fallback();
    sent = r.request().postDataJSON() as Record<string, unknown>;
    return r.fulfill({ status: 201, json: detail });
  });
  await page.route(`**/api/v1/o/acme/finance/loans/${CAR}`, (r) => r.fulfill({ json: detail }));

  // 1. Finance → Loans → "Add loan".
  await page.goto(`/o/${ORG}/finance/loans`);
  await page.getByRole("link", { name: "Add loan" }).first().click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/finance/loans/new$`));
  // 2. Type, lender, amount, rate, term, monthly, first payment.
  await page.getByRole("radio", { name: /Vehicle loan/ }).check();
  await page.getByLabel("Lender", { exact: true }).click();
  await page.getByRole("option", { name: /RBC Royal Bank/ }).click();
  await page.getByLabel("Amount", { exact: true }).fill("35000");
  await page.getByLabel("Annual rate").fill("6.99%");
  await page.getByLabel("Term (months)").fill("60");
  await page.getByLabel("Payments", { exact: true }).selectOption("monthly");
  await page.getByLabel("First payment").fill("2026-12-01");
  // 3. Schedule card (the payment, total interest and payoff date come with FN-02's preview).
  await expect(page.getByText("60 payments · Monthly")).toBeVisible();
  // 4. Accounts: the loan's own liability sub-account and the interest expense; the bank.
  await expect(page.getByText("2701 Vehicle loan — RBC Royal Bank")).toBeVisible();
  await expect(page.getByText("6050 Interest expense")).toBeVisible();
  await page.getByLabel("Paid from").selectOption("a-1010");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Save loan" }).click();
  await expect.poll(() => sent.provision_accounts).toBe(true);
  expect(sent).toMatchObject({
    type: "vehicle",
    contact: RBC,
    principal: "35000",
    nominal_annual_rate: "6.99%",
    term_months: 60,
    payment_frequency: "monthly",
    first_payment_date: "2026-12-01",
    bank_account: "a-1010",
  });
  await expect(page).toHaveURL(new RegExp(`/finance/loans/${CAR}$`));
});
