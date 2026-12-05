import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * FN-05-T12 — finance report screens in the shared runner on a mocked API (wireframes FN-05.1 –
 * FN-05.3): the five reports are listed under Finance on the report home; the loan continuity
 * runs with the book switch (Accounting · Tax · Side by side) and a loan figure opens the drill
 * drawer with the loan's schedule lines and the journal lines behind it; the interest report in the
 * tax book shows the tax-adjustment suggestion and creates the draft once; axe passes.
 */
const ORG = "acme";
const REPORTS = `**/api/v1/o/${ORG}/reports`;
const LOAN = "11111111-1111-4111-8111-111111111111";
const PERIOD_PARAMS = [
  { name: "date_from", kind: "date", default: null, choices: [], required: true },
  { name: "date_to", kind: "date", default: null, choices: [], required: true },
  {
    name: "book",
    kind: "choice",
    default: "accounting",
    choices: ["accounting", "tax", "side_by_side"],
    required: false,
  },
];
const report = (id: string, slug: string, name: string, params = PERIOD_PARAMS) => ({
  id,
  slug,
  name,
  description: `${name} (FN-05).`,
  category: "finance",
  feature: "finance.reports.read",
  product: "finance",
  product_name: "Finance",
  params,
  available: true,
  favourite: false,
  book: null,
});
const FINANCE = [
  report("loan_continuity", "loan-continuity", "Loan continuity"),
  report("interest_by_loan", "interest-by-loan", "Interest by loan and period", [
    ...PERIOD_PARAMS,
    { name: "by", kind: "choice", default: "loan", choices: ["loan", "month"], required: false },
  ]),
  report("loan_schedule_summary", "loan-schedule-summary", "Loan schedule summary", [
    { name: "as_of", kind: "date", default: null, choices: [], required: false },
  ]),
  report("credit_terms_report", "credit-terms-report", "Credit terms"),
  report("shareholder_loans", "shareholder-loans", "Shareholder loans"),
];
const HEADER = {
  title: "Loan continuity",
  display_name: "Maple & Pine Supply Co.",
  legal_name: "Maple & Pine Supply Co. Ltd.",
  period_label: "1 Nov 2026 to 31 Mar 2027",
  status_label: "",
  basis_label: "Basis: Accrual (organisation default)",
  book_label: "Accounting book",
};
const span = { from: "2026-11-01", to: "2027-03-31" };
const CONTINUITY = {
  report: "loan_continuity",
  params: { date_from: "2026-11-01", date_to: "2027-03-31", book: "accounting" },
  columns: [
    "Opening",
    "Additions",
    "Principal repaid",
    "Interest charged",
    "Interest paid",
    "Closing",
    "Current portion",
    "Long-term portion",
  ].map((label, i) => ({ key: `c${i}`, label })),
  rows: [
    {
      key: "section:borrowed",
      label: "Borrowed",
      kind: "section",
      level: 0,
      values: [],
      drill: null,
      notes: {},
    },
    {
      key: `loan:${LOAN}`,
      label: "Vehicle loan — RBC Royal Bank",
      kind: "row",
      level: 1,
      values: [
        "0.00",
        "35000.00",
        "2023.17",
        "800.12",
        "780.40",
        "32976.83",
        "6321.40",
        "26655.43",
      ],
      drill: {
        account: "2690.01",
        book: "accounting",
        loan: LOAN,
        columns: Array.from({ length: 8 }, () => ({ account: "2690.01", ...span })),
      },
      notes: {},
    },
    {
      key: "total:borrowed",
      label: "Total borrowed",
      kind: "total",
      level: 0,
      values: [
        "0.00",
        "35000.00",
        "2023.17",
        "800.12",
        "780.40",
        "32976.83",
        "6321.40",
        "26655.43",
      ],
      drill: null,
      notes: {},
    },
  ],
  totals: [],
  header: HEADER,
  notes: "",
  unplaced_notes: [],
  alerts: [],
};

async function mockHome(page: Page) {
  await mockCsrf(page);
  await page.route(REPORTS, (r) =>
    r.fulfill({
      json: {
        categories: [{ key: "finance", reports: FINANCE }],
        favourites: [],
        drafts: [],
        published: [],
        custom: [],
      },
    }),
  );
  await page.route(`${REPORTS}/*/book`, (r) => r.fulfill({ status: 204, body: "" }));
}

test("finance reports are listed under Finance", async ({ page }) => {
  await mockHome(page);
  await page.goto(`/o/${ORG}/reports`);
  await page.getByRole("button", { name: "Finance" }).click();
  for (const item of FINANCE) await expect(page.getByText(item.name).first()).toBeVisible();
  await expectAccessible(page);
});

test("loan continuity: book switch and drill to schedule lines and journals", async ({ page }) => {
  await mockHome(page);
  await page.route(`${REPORTS}/loan-continuity/run*`, (r) => r.fulfill({ json: CONTINUITY }));
  await page.route(`${REPORTS}/loan-continuity/drill*`, (r) =>
    r.fulfill({
      json: {
        account: { id: "a1", code: "2690.01", name: "Vehicle loan — RBC Royal Bank" },
        total: "-32976.83",
        count: 1,
        page: 1,
        pages: 1,
        lines: [
          {
            date: "2026-11-15",
            journal: "1001",
            narration: "Disbursement",
            description: "",
            amount: "-35000.00",
            source: {
              type: "finance.loan",
              url: "/o/acme/accounting/journals/j0",
              journal_url: "/o/acme/accounting/journals/j0",
            },
          },
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/finance/loans/${LOAN}/schedule*`, (r) =>
    r.fulfill({
      json: {
        lines: [
          {
            n: 1,
            due: "2026-12-01",
            date: "2026-12-01",
            opening: "35000.00",
            payment: "692.88",
            extra: "0.00",
            interest: "203.88",
            principal: "489.00",
            closing: "34511.00",
            cumulative_interest: "203.88",
            status: "posted",
            negative_amortisation: false,
            posted_journal: { id: "j1", number: "1042", date: "2026-12-01", status: "posted" },
            draws: null,
            repayments: null,
          },
        ],
      },
    }),
  );
  await page.goto(`/o/${ORG}/reports/loan-continuity?date_from=2026-11-01&date_to=2027-03-31`);
  await expect(page.getByRole("heading", { name: "Loan continuity", level: 1 })).toBeVisible();
  await expect(page.getByRole("group", { name: "Book" })).toBeVisible();
  const table = page.getByRole("table", { name: "Loan continuity" });
  await expect(table.getByText("Vehicle loan — RBC Royal Bank")).toBeVisible();
  await table
    .getByRole("button", { name: /Vehicle loan — RBC Royal Bank.*Closing/ })
    .first()
    .click();
  await expect(page.locator(`[data-loan-schedule-drill="${LOAN}"]`)).toContainText("No. 1");
  await expect(page.getByRole("link", { name: "Journal 1042" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open the loan" })).toBeVisible();
  await expectAccessible(page);
});

test("interest report in the tax book: suggestion and draft", async ({ page }) => {
  await mockHome(page);
  let posted = 0;
  const suggestion = {
    kind: "penalty_interest",
    date_from: "2026-07-01",
    date_to: "2026-07-31",
    amount: "75.00",
    bills: [{ bill: "BILL-0007", supplier: "Cedar Supply Co.", amount: "75.00" }],
    account: "6055",
    category: "fines_penalties",
    schedule1_line: "128",
    lines: [
      { account: "3560", debit: "75.00", credit: "0.00", book: "tax" },
      {
        account: "6055",
        debit: "0.00",
        credit: "75.00",
        book: "tax",
        tax_category: "fines_penalties",
      },
    ],
    existing: null,
  };
  await page.route(`${REPORTS}/interest-by-loan/run*`, (r) =>
    r.fulfill({
      json: {
        ...CONTINUITY,
        report: "interest_by_loan",
        params: { date_from: "2026-07-01", date_to: "2026-07-31", book: "tax", by: "loan" },
        columns: [
          { key: "accrued", label: "Accrued (P&L)" },
          { key: "paid", label: "Paid" },
          { key: "outstanding", label: "Accrued − paid" },
        ],
        rows: [
          {
            key: "tax_adjustments:expense",
            label: "Tax adjustments (K-07)",
            kind: "row",
            level: 1,
            values: ["-75.00", null, null],
            drill: null,
            notes: {},
          },
        ],
        header: { ...HEADER, title: "Interest by loan and period", book_label: "Tax book" },
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/finance/tax-adjustments/penalty-interest*`, (r) => {
    if (r.request().method() === "POST") {
      posted += 1;
      return r.fulfill({
        status: 201,
        json: {
          ...suggestion,
          existing: { id: "e1", number: null, status: "draft", date: "2026-07-31" },
        },
      });
    }
    return r.fulfill({ json: suggestion });
  });
  await page.goto(
    `/o/${ORG}/reports/interest-by-loan?date_from=2026-07-01&date_to=2026-07-31&book=tax`,
  );
  const card = page.locator("[data-tax-suggestions]");
  await expect(card).toContainText("Not-deductible penalty interest");
  await card.getByRole("button", { name: "Create draft" }).click();
  await expect(card.getByRole("status")).toContainText("Draft journal created");
  await expect(card.locator("[data-existing-journal]")).toBeVisible();
  expect(posted).toBe(1);
  await expectAccessible(page);
});
