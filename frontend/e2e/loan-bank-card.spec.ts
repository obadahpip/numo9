import { expect, test, type Page } from "@playwright/test";

import { blocking, runAxe } from "../../packages/ui/e2e/a11y";

import { mockCsrf } from "./auth-helpers";
import { CAR, ORG, carPostings } from "./postings-fixtures";

/**
 * FN-03-T15 — the "Looks like a payment on … (#14 of 60)" card on the Reconcile screen's Match
 * tab (mocked API): the evidence chips and the split preview are the matcher's; Confirm posts the
 * split (`confirm-bank-match`) and the line leaves the list; a line paying 50.00 more opens the
 * difference prompt and nothing posts until a choice is made; the loan's Postings tab lists the
 * same cards.
 */
const ACCOUNT_ID = "6ca1b880-64f7-4053-80e3-0c3618895553";
const BASE = `**/api/v1/o/${ORG}/bank-accounts/${ACCOUNT_ID}`;
const LINE_1 = "00000000-0000-4000-8000-000000000001";
const LINE_2 = "00000000-0000-4000-8000-000000000002";

const ACCOUNT = {
  id: ACCOUNT_ID,
  type: "chequing",
  type_label: "Chequing",
  display_name: "RBC Chequing",
  institution: "RBC Royal Bank",
  currency: "CAD",
  masked_number: "",
  ledger_account: { id: "a1", code: "1010", name: "Chequing account" },
  ledger_balance: "0.00",
  statement_balance: null,
  statement_balance_date: null,
  is_reconciled_tracking: true,
  is_liability: false,
  archived_at: null,
  transaction_count: 0,
  last_activity: null,
};

const line = (id: string, date: string, amount: string) => ({
  id,
  date,
  amount,
  description: "RBC LOAN PMT 0418",
  payee: "",
  reference: "",
  status: "uncoded",
  reconciled: false,
  match: null,
});

function suggestion(lineId: string, amount: string, n: number, difference: string) {
  return {
    loan: {
      id: CAR,
      label: "Vehicle loan — RBC Royal Bank",
      reference: "VL-2026-0418",
      direction: "borrowed",
    },
    payment: {
      n,
      count: 60,
      date: n === 14 ? "2028-01-01" : "2028-02-01",
      payment: "692.88",
      interest: n === 14 ? "165.52" : "162.45",
      principal: n === 14 ? "527.36" : "530.43",
      closing: n === 14 ? "27888.58" : "27358.15",
      status: "scheduled",
      late_fee: "0.00",
    },
    bank_line: {
      kind: "statement_line",
      id: lineId,
      bank_account: ACCOUNT_ID,
      date: n === 14 ? "2028-01-02" : "2028-02-01",
      amount,
      direction: "out",
      payee: "",
      description: "RBC LOAN PMT 0418",
      reference: "",
    },
    score: 98,
    days: n === 14 ? 1 : 0,
    reasons: { amount: difference === "0.00" ? 40 : 30, date: 28, contact: 15, reference: 15 },
    difference,
    preview: [
      {
        account: { id: "l", code: "2701", name: "Vehicle loan — RBC Royal Bank" },
        debit: n === 14 ? "527.36" : "530.43",
        credit: "0.00",
      },
      {
        account: { id: "i", code: "6050", name: "Interest expense" },
        debit: n === 14 ? "165.52" : "162.45",
        credit: "0.00",
      },
      {
        account: { id: "b", code: "1010", name: "Chequing account" },
        debit: "0.00",
        credit: "692.88",
      },
    ],
  };
}

async function mockReconcile(page: Page, confirms: unknown[]) {
  let left = [line(LINE_1, "2028-01-02", "-692.88"), line(LINE_2, "2028-02-01", "-742.88")];
  await mockCsrf(page);
  await page.route(BASE, (r) => r.fulfill({ json: ACCOUNT }));
  await page.route(`${BASE}/reconcile/settings`, (r) =>
    r.fulfill({
      json: { enabled: true, opening_balance: "0.00", opening_date: null, date_window: 7 },
    }),
  );
  await page.route(`${BASE}/reconcile/lines*`, (r) =>
    r.fulfill({
      json: { results: left, counts: { reconciled: 0, unreconciled: left.length, total: 2 } },
    }),
  );
  await page.route(`${BASE}/reconcile/suggestions*`, (r) =>
    r.fulfill({ json: { line: left[0], suggestions: [] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/finance/bank-suggestions*`, (r) => {
    const id = new URL(r.request().url()).searchParams.get("statement_line");
    return r.fulfill({
      json: {
        results:
          id === LINE_1
            ? [suggestion(LINE_1, "692.88", 14, "0.00")]
            : [suggestion(LINE_2, "742.88", 15, "50.00")],
      },
    });
  });
  await page.route(`**/api/v1/o/${ORG}/finance/loans/${CAR}/confirm-bank-match`, async (r) => {
    const body = r.request().postDataJSON() as { statement_line: string };
    confirms.push(body);
    left = left.filter((l) => l.id !== body.statement_line);
    await r.fulfill({
      status: 201,
      json: {
        posting: { entry: { label: "JE-000440" } },
        difference: "0.00",
        choice: "",
        version: null,
      },
    });
  });
}

test("reconcile: the loan card shows the split and confirm posts it", async ({ page }) => {
  const confirms: unknown[] = [];
  await mockReconcile(page, confirms);
  await page.goto(`/o/${ORG}/banking/${ACCOUNT_ID}/reconcile`);
  const card = page.getByTestId("loan-suggestion");
  await expect(card.getByRole("heading")).toHaveText(
    "Looks like a payment on Vehicle loan — RBC Royal Bank (#14 of 60)",
  );
  for (const chip of [
    "Amount equal",
    "1 day from the due date",
    "Payee is the lender",
    "Reference VL-2026-0418",
  ]) {
    await expect(card.getByText(chip, { exact: true })).toBeVisible();
  }
  const preview = card.getByRole("table", { name: "It will post" });
  await expect(preview.getByRole("row").nth(1)).toContainText("2701 Vehicle loan — RBC Royal Bank");
  await expect(preview.getByRole("row").nth(1)).toContainText("$527.36");
  await expect(preview.getByRole("row").nth(3)).toContainText("$692.88");
  await expect(card).toContainText("Balance after: $27,888.58");
  // axe on the card itself (the Reconcile screen's own line list is F-05's)
  expect(blocking(await runAxe(page, { include: '[data-testid="loan-suggestion"]' }))).toEqual([]);
  await card.getByRole("button", { name: "Confirm loan payment" }).click();
  await expect(
    page
      .getByText("Payment 14 of Vehicle loan — RBC Royal Bank posted as journal JE-000440.")
      .first(),
  ).toBeVisible();
  expect(confirms).toEqual([
    { n: 14, statement_line: LINE_1, difference: null, variance_account: null },
  ]);

  // the next line pays 50.00 more: nothing posts until the difference has a place
  const next = page.getByTestId("loan-suggestion");
  await expect(next.getByRole("heading")).toContainText("(#15 of 60)");
  const prompt = next.getByTestId("loan-difference");
  await expect(prompt).toContainText("$742.88 — $50.00 more than payment 15 ($692.88)");
  const confirm = next.getByRole("button", { name: "Confirm loan payment" });
  await expect(confirm).toBeDisabled();
  await prompt.getByRole("radio", { name: /Extra principal/ }).click();
  await confirm.click();
  await expect.poll(() => confirms.length).toBe(2);
  expect(confirms[1]).toEqual({
    n: 15,
    statement_line: LINE_2,
    difference: "extra",
    variance_account: null,
  });
});

test("postings tab: bank lines that look like payments", async ({ page }) => {
  await mockCsrf(page);
  const LOAN = `**/api/v1/o/${ORG}/finance/loans/${CAR}`;
  await page.route(`${LOAN}/postings*`, (r) => r.fulfill({ json: carPostings() }));
  await page.route(`${LOAN}/statement-match*`, (r) =>
    r.fulfill({ json: { statement: null, match: null } }),
  );
  await page.route(`${LOAN}/bank-suggestions*`, (r) =>
    r.fulfill({ json: { results: [suggestion(LINE_1, "692.88", 14, "0.00")] } }),
  );
  await page.goto(`/o/${ORG}/finance/loans/${CAR}?tab=postings`);
  const section = page.getByTestId("loan-bank-lines");
  await expect(section.getByTestId("loan-suggestion")).toContainText("(#14 of 60)");
  await expect(section.getByRole("button", { name: "Confirm loan payment" })).toBeEnabled();
});
