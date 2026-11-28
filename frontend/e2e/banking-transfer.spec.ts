import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * F-06-T07 — the transfer dialog: balances under the pickers, swap, preset chips, and the F-07
 * negative-balance warning inline **before** saving (the reason is sent with the transfer). The
 * API answers are the shapes of the real API (backend/tests/test_banking_transfers_check_api.py,
 * test_banking_transfers_api.py); the same behaviour runs in Vitest
 * (src/banking/TransferDialog.test.tsx).
 */
const ORG = "acme";
const CHEQUING = "b1b1b1b1-0000-4000-8000-000000000001";
const PETTY = "b1b1b1b1-0000-4000-8000-000000000003";

const bank = (id: string, type: string, name: string, balance: string) => ({
  id,
  type,
  type_label: type,
  display_name: name,
  institution: "",
  currency: "CAD",
  masked_number: "",
  ledger_account: { id: `gl-${id}`, code: "1000", name },
  ledger_balance: balance,
  statement_balance: null,
  statement_balance_date: null,
  is_reconciled_tracking: false,
  is_liability: false,
  archived_at: null,
  transaction_count: 0,
  last_activity: null,
});

const SHORTFALL = {
  account: { id: `gl-${PETTY}`, label: "1010 · Petty Cash" },
  message: "Petty Cash would be −994.17 on 15 Jun 2026",
  action: "warn",
  account_type: "cash",
  remedies: [],
};

async function mockApi(page: Page, shortfalls: unknown[]): Promise<Record<string, unknown>[]> {
  const posted: Record<string, unknown>[] = [];
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/bank-accounts?*`, (r) =>
    r.fulfill({
      json: {
        results: [
          bank(CHEQUING, "chequing", "TD Chequing", "5000.00"),
          bank(PETTY, "cash", "Petty Cash", "-417.22"),
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/bank-transfers/check`, (r) =>
    r.fulfill({
      json: { ok: !shortfalls.length, errors: [], shortfalls, adviser: true, may_override: true },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/bank-transfers`, (r) => {
    const body = r.request().postDataJSON() as Record<string, unknown>;
    posted.push(body);
    return r.fulfill({
      status: 201,
      json: {
        id: "t1",
        from_account: { id: body.from_account, name: "Petty Cash", type: "cash" },
        to_account: { id: body.to_account, name: "TD Chequing", type: "chequing" },
        amount: body.amount,
        currency: "CAD",
      },
    });
  });
  await page.route(`**/api/v1/o/${ORG}/bank-accounts/*/register*`, (r) =>
    r.fulfill({ status: 404, json: {} }),
  );
  return posted;
}

test.use({ viewport: { width: 1440, height: 900 } });

test("balances under the pickers, swap and the Fund petty cash preset", async ({ page }) => {
  await mockApi(page, []);
  await page.goto(`/o/${ORG}/banking/transfer`);
  const dialog = page.getByRole("dialog", { name: "Transfer money" });
  await dialog.getByRole("button", { name: "Fund petty cash" }).click();
  await expect(dialog.getByRole("combobox", { name: "From" })).toHaveValue(CHEQUING);
  await expect(dialog.getByRole("combobox", { name: "To" })).toHaveValue(PETTY);
  await expect(dialog.getByText("Balance: $5,000.00")).toBeVisible();
  await expect(dialog.getByText("Balance: -$417.22")).toBeVisible();
  await dialog.getByRole("button", { name: "Swap accounts" }).click();
  await expect(dialog.getByRole("combobox", { name: "From" })).toHaveValue(PETTY);
  await expectAccessible(page);
});

test("the negative-balance warning appears before save; the reason is sent", async ({ page }) => {
  const posted = await mockApi(page, [SHORTFALL]);
  await page.goto(`/o/${ORG}/banking/transfer?from=${PETTY}&to=${CHEQUING}&date=2026-06-15`);
  const dialog = page.getByRole("dialog", { name: "Transfer money" });
  await dialog.getByRole("textbox", { name: "Amount" }).fill("576.95");
  const panel = dialog.locator("[data-negative-balance='warn']");
  await expect(panel).toContainText("Petty Cash would be −994.17 on 15 Jun 2026");
  expect(posted).toEqual([]);
  const save = dialog.getByRole("button", { name: "Transfer", exact: true });
  await expect(save).toBeDisabled();
  await panel.getByLabel("Reason for saving it anyway").fill("Owner tops the float up Monday.");
  await save.click();
  await expect(page).toHaveURL(`/o/${ORG}/banking/${PETTY}`);
  expect(posted[0]).toMatchObject({
    from_account: PETTY,
    to_account: CHEQUING,
    amount: "576.95",
    override_reason: "Owner tops the float up Monday.",
  });
});
