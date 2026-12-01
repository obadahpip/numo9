import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";

/**
 * R-02-T10 — revaluation wizard: Settings → Currencies → "Revalue foreign balances", choose 30 Jun,
 * preview the open foreign receivable, payable and bank balance at the day's rate, post with one
 * click. Acceptance: preview = posted — what the POST answers (the rows the server posted) is
 * exactly what the preview table showed, and the journal and its automatic reversal on 1 Jul
 * are named. API mocked (backend half: backend/tests/test_fx_revaluation.py).
 */
const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
const API = `**/api/v1/o/${ORG}`;

const ROWS = [
  {
    kind: "receivable",
    account: { id: "a1", code: "1100", name: "Accounts receivable" },
    contact: { id: "c1", name: "Lakeside Outfitters LLC" },
    currency: "USD",
    foreign_balance: "1130.00",
    carried: "1546.29",
    rate: "1.3500000000",
    revalued: "1525.50",
    adjustment: "-20.79",
  },
  {
    kind: "payable",
    account: { id: "a2", code: "2000", name: "Accounts payable" },
    contact: { id: "c2", name: "Acme Tiles Inc." },
    currency: "USD",
    foreign_balance: "-500.00",
    carried: "-684.20",
    rate: "1.3500000000",
    revalued: "-675.00",
    adjustment: "9.20",
  },
  {
    kind: "bank",
    account: { id: "a3", code: "1010", name: "TD US Dollar" },
    contact: null,
    currency: "USD",
    foreign_balance: "1000.00",
    carried: "1368.40",
    rate: "1.3500000000",
    revalued: "1350.00",
    adjustment: "-18.40",
  },
];

async function mockRevaluation(page: Page) {
  const posted: Record<string, unknown>[] = [];
  await page.route(`${API}/currencies**`, (route) =>
    route.fulfill({
      json: {
        base_currency: "CAD",
        base_locked: true,
        first_posting_date: "2026-01-15",
        show_currency_code: false,
        results: [],
        available: [{ code: "CAD", name: "Canadian Dollar", decimals: 2 }],
      },
    }),
  );
  await page.route(`${API}/fx-revaluations**`, (route) => {
    const request = route.request();
    if (request.url().includes("/fx-revaluations/preview")) {
      const date = new URL(request.url()).searchParams.get("date");
      return route.fulfill({
        json: { date, reverse_on: "2026-07-01", rows: ROWS, total: "-29.99", posted: null },
      });
    }
    if (request.method() === "POST") {
      posted.push(jsonBody(route));
      return route.fulfill({
        status: 201,
        json: {
          id: "r1",
          date: "2026-06-30",
          reverse_on: "2026-07-01",
          total: "-29.99",
          status: "posted",
          reversed_on: null,
          journal: { id: "j1", number: "JE-000042", url: `/o/${ORG}/accounting/journals/j1` },
          rows: ROWS,
        },
      });
    }
    return route.fulfill({ json: { results: [] } });
  });
  return posted;
}

test.use({ viewport: { width: 1280, height: 1000 } });

test.beforeEach(async ({ page }) => {
  await mockCsrf(page);
});

test("revaluation wizard: preview = posted", async ({ page }) => {
  await mockEntitlements(page, ORG, entitlements({ package: "starter" }));
  const posted = await mockRevaluation(page);
  await page.goto(`/o/${ORG}/settings/currencies`);
  await page.getByRole("link", { name: "Revalue foreign balances" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Revalue foreign balances" }),
  ).toBeVisible();
  await page.getByLabel("Revaluation date").fill("2026-06-30");
  await page.getByRole("button", { name: "Preview" }).click();
  const table = page.getByRole("table", { name: "Revaluation at 30 Jun 2026" });
  await expect(table).toBeVisible();
  const shown = await table
    .locator("tbody tr")
    .evaluateAll((rows) =>
      rows.map((row) => Array.from(row.querySelectorAll("td")).map((cell) => cell.textContent)),
    );
  expect(shown).toHaveLength(3);
  await expect(table.locator("[data-revaluation-total]")).toHaveText("-$29.99");
  await expect(page.getByText("The journal reverses itself on 1 Jul 2026.")).toBeVisible();
  await expectAccessible(page);

  const answer = page.waitForResponse(
    (response) =>
      response.url().endsWith("/fx-revaluations") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Post revaluation" }).click();
  const body = await (await answer).json();
  expect(posted).toEqual([{ date: "2026-06-30" }]);
  // preview = posted: the rows the server posted are the rows the table showed
  expect(body.rows).toEqual(ROWS);
  const cad = (value: string) =>
    (value.startsWith("-") ? "-$" : "$") +
    Number(value.replace("-", "")).toLocaleString("en-CA", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  body.rows.forEach((row: (typeof ROWS)[number], index: number) => {
    expect(shown[index]?.[1]).toBe(cad(row.carried));
    expect(shown[index]?.[3]).toBe(cad(row.revalued));
    expect(shown[index]?.[4]).toContain(cad(row.adjustment));
  });
  await expect(
    page.getByText("Posted journal JE-000042: net -$29.99. It reverses itself on 1 Jul 2026."),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Open the journal" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/j1`,
  );
});
