import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { pickAccount } from "./journal-helpers";

/**
 * gap-27 / gap-33 (F-07-T11) — the teardown fixture in the journal editor: REFINED's two journals
 * crediting Petty Cash, journal 1 (3 Jun 2026, 417.22) and journal 2 (15 Jun 2026, 576.95), with
 * no money ever put into the float. Xero posted both silently (Petty Cash −994.17). Here the
 * owner (not an adviser) sees the inline panel in its block state as soon as journal 1 is typed
 * and can't post; the adviser, entering journal 2 after journal 1, is warned with the running
 * total ("Petty Cash would be −994.17 on 15 Jun 2026") and posts it only with a reason.
 *
 * The API answers below are the shapes and figures the real API gives for these journals —
 * backend/tests/test_banking_cash_teardown.py runs the same scenario end to end.
 */
const ORG = "refined";
const PETTY = "10001000-0000-4000-8000-000000000001";
const TRAVEL = "59205920-0000-4000-8000-000000000002";
const FEES = "55905590-0000-4000-8000-000000000003";
const JOURNAL = "99999999-0000-4000-8000-000000000009";

const account = (id: string, code: string, name: string, type: string, subtype: string) => ({
  id,
  code,
  name,
  description: "",
  type,
  type_label: type,
  subtype,
  subtype_label: subtype,
  parent: null,
  depth: 0,
  has_children: false,
  system_role: "",
  system_role_label: "",
  is_bank: subtype === "bank",
  gifi: null,
  require_contact: false,
  require_tracking: false,
  require_attachment: false,
  default_tax_key: "",
  status: "active",
  archived_at: null,
  balance: { accounting: "0.00", tax: "0.00" },
});

const shortfall = (lowest: string, on: string, message: string, action: string) => ({
  account: { id: PETTY, label: "1000 · Petty Cash" },
  change: lowest,
  at_date: lowest,
  date: on,
  at_today: lowest,
  today: "2026-06-15",
  lowest,
  lowest_on: on,
  message,
  action,
  account_type: "cash",
});

const FIRST = "Petty Cash would be −417.22 on 3 Jun 2026";
const BOTH = "Petty Cash would be −994.17 on 15 Jun 2026";

async function mockJournalApi(
  page: Page,
  check: Record<string, unknown>,
): Promise<Record<string, unknown>[]> {
  const posted: Record<string, unknown>[] = [];
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/accounts?*`, (route) =>
    route.fulfill({
      json: {
        count: 3,
        results: [
          account(PETTY, "1000", "Petty Cash", "asset", "bank"),
          account(FEES, "5590", "Business Fees & Licenses", "expense", "operating_expense"),
          account(TRAVEL, "5920", "Travel", "expense", "operating_expense"),
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/journals/check`, (route) =>
    route.fulfill({
      json: { ok: false, errors: [], needs: { attachment: false, contact_lines: [] }, ...check },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/journals`, (route) => {
    posted.push(route.request().postDataJSON() as Record<string, unknown>);
    return route.fulfill({ status: 201, json: { id: JOURNAL, status: "posted" } });
  });
  await page.route(`**/api/v1/o/${ORG}/journals/${JOURNAL}`, (route) =>
    route.fulfill({ status: 404, json: {} }),
  );
  return posted;
}

async function fill(page: Page, date: string, code: string, name: RegExp, amount: string) {
  await page.goto(`/o/${ORG}/accounting/journals/new`);
  await page.getByLabel("Date", { exact: true }).fill(date);
  await pickAccount(page, 1, code, name);
  await page.getByLabel("Debit, line 1").fill(amount);
  await pickAccount(page, 2, "Petty", /Petty Cash/);
  await page.getByLabel("Credit, line 2").fill(amount);
}

test.use({ viewport: { width: 1440, height: 900 } });

test("gap-27/33: journal 1 crediting Petty Cash is blocked for the owner", async ({ page }) => {
  const posted = await mockJournalApi(page, {
    adviser: false,
    shortfalls: [shortfall("-417.22", "2026-06-03", FIRST, "block")],
  });
  await fill(page, "2026-06-03", "5590", /Business Fees/, "417.22");
  const panel = page.locator("[data-negative-balance='block']");
  await expect(panel).toBeVisible();
  await expect(panel).toContainText(FIRST);
  await expect(panel).toContainText("Who can override: your adviser");
  await expect(page.getByRole("dialog")).toHaveCount(0); // inline, not a modal
  await expect(page.getByRole("button", { name: "Post journal" })).toBeDisabled();
  await expectAccessible(page);
  expect(posted).toEqual([]);
});

test("gap-27/33: journal 2 warns the adviser with the running total, posted with a reason", async ({
  page,
}) => {
  const posted = await mockJournalApi(page, {
    adviser: true,
    shortfalls: [shortfall("-994.17", "2026-06-15", BOTH, "warn")],
  });
  await fill(page, "2026-06-15", "5920", /Travel/, "576.95");
  await expect(page.locator("[data-negative-balance='warn']")).toContainText(BOTH);
  await page.getByRole("button", { name: "Post journal" }).click();
  const dialog = page.getByRole("dialog", { name: "Post below zero?" });
  await expect(dialog).toContainText(BOTH);
  await dialog
    .getByLabel("Reason (at least 10 characters)")
    .fill("Owner paid the trade show travel personally.");
  await dialog.getByRole("button", { name: "Post with this reason" }).click();
  await expect(page).toHaveURL(`/o/${ORG}/accounting/journals/${JOURNAL}`);
  expect(posted).toHaveLength(1);
  expect(posted[0]).toMatchObject({
    date: "2026-06-15",
    override_reason: "Owner paid the trade show travel personally.",
    lines: [
      { account: TRAVEL, debit: "576.95" },
      { account: PETTY, credit: "576.95" },
    ],
  });
});
