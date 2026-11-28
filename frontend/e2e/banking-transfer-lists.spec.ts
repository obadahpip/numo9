import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * F-06-T08 — a transfer is visible on both accounts' pages (out on Chequing, in on Petty Cash);
 * on an account page Alt+T opens the transfer dialog with that account as From; elsewhere in the
 * organisation Alt+T (like `N T`) opens `/banking/transfer`. The list API matches either side
 * (backend/tests/test_banking_transfers_api.py); the same behaviour runs in Vitest
 * (src/banking/TransfersList.test.tsx).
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
  transaction_count: 1,
  last_activity: null,
});

const ACCOUNTS = [
  bank(CHEQUING, "chequing", "TD Chequing", "4000.00"),
  bank(PETTY, "cash", "Petty Cash", "1000.00"),
];

const TRANSFER = {
  id: "t1",
  from_account: { id: CHEQUING, name: "TD Chequing", type: "chequing" },
  to_account: { id: PETTY, name: "Petty Cash", type: "cash" },
  date: "2026-06-15",
  amount: "1000.00",
  currency: "CAD",
  reference: "Float",
  status: "posted",
  voided_at: null,
  journal: { id: "j1", number: 12 },
  override: null,
};

async function mockApi(page: Page) {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/bank-accounts?*`, (r) =>
    r.fulfill({ json: { results: ACCOUNTS } }),
  );
  for (const account of ACCOUNTS) {
    await page.route(`**/api/v1/o/${ORG}/bank-accounts/${account.id}/register*`, (r) =>
      r.fulfill({ json: { account, results: [] } }),
    );
  }
  await page.route(`**/api/v1/o/${ORG}/bank-transfers?*`, (r) =>
    r.fulfill({ json: { results: [TRANSFER] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/bank-transfers/check`, (r) =>
    r.fulfill({
      json: { ok: true, errors: [], shortfalls: [], adviser: false, may_override: true },
    }),
  );
}

test.use({ viewport: { width: 1440, height: 900 } });

test("the transfer shows on both accounts: out of Chequing, into Petty Cash", async ({ page }) => {
  await mockApi(page);
  await page.goto(`/o/${ORG}/banking/${CHEQUING}`);
  const out = page.locator("[data-transfers] tr[data-transfer='t1']");
  await expect(out).toHaveAttribute("data-direction", "out");
  await expect(out).toContainText("To Petty Cash");
  await expect(out).toContainText("$1,000.00");
  await expectAccessible(page);

  await page.goto(`/o/${ORG}/banking/${PETTY}`);
  const into = page.locator("[data-transfers] tr[data-transfer='t1']");
  await expect(into).toHaveAttribute("data-direction", "in");
  await expect(into).toContainText("From TD Chequing");
});

test("Alt+T on an account page opens the dialog with the account as From", async ({ page }) => {
  await mockApi(page);
  await page.goto(`/o/${ORG}/banking/${PETTY}`);
  await expect(page.locator("[data-transfers]")).toBeVisible();
  await page.locator("body").click();
  await page.keyboard.press("Alt+t");
  const dialog = page.getByRole("dialog", { name: "Transfer money" });
  await expect(dialog.getByRole("combobox", { name: "From" })).toHaveValue(PETTY);
  await expect(page).toHaveURL(`/o/${ORG}/banking/${PETTY}`); // in place
});

test("Alt+T elsewhere opens the transfer screen", async ({ page }) => {
  await mockApi(page);
  await page.goto(`/o/${ORG}/settings/general`);
  await page.locator("body").click();
  await page.keyboard.press("Alt+t");
  await expect(page).toHaveURL(`/o/${ORG}/banking/transfer`);
  await expect(page.getByRole("dialog", { name: "Transfer money" })).toBeVisible();
});
