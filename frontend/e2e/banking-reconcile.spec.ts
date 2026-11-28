import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * F-05-T12 — the two-pane reconcile screen, keyboard only: 50 of 52 statement lines reconciled
 * with J / K and Enter, the progress bar moving ("50 of 52 lines reconciled"), the Undo snackbar
 * (Ctrl+Z unreconciles with the reason "Undone"), and the screen hidden for an account with
 * reconciliation off. The API's rules (cent equality, one active match per line, the lock) are
 * tested on the real API in backend/tests/test_reconciliation_api.py; the same behaviour runs in
 * Vitest (src/banking/reconcile/ReconcileScreen.test.tsx).
 */
const ORG = "acme";
const ID = "6ca1b880-64f7-4053-80e3-0c3618895553";
const BASE = `**/api/v1/o/${ORG}/bank-accounts/${ID}`;

const ACCOUNT = {
  id: ID,
  type: "chequing",
  type_label: "Chequing",
  display_name: "Business Chequing",
  institution: "RBC Royal Bank",
  currency: "CAD",
  masked_number: "",
  ledger_account: { id: "a1", code: "1000", name: "Business Chequing" },
  ledger_balance: "0.00",
  statement_balance: null,
  statement_balance_date: null,
  is_reconciled_tracking: true,
  is_liability: false,
  archived_at: null,
  transaction_count: 0,
  last_activity: null,
};

interface Line {
  id: string;
  date: string;
  amount: string;
  description: string;
  payee: string;
  reference: string;
  status: string;
  reconciled: boolean;
  match: string | null;
}

const LINES: Line[] = Array.from({ length: 52 }, (_, i) => ({
  id: `00000000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`,
  date: `2026-05-${String((i % 28) + 1).padStart(2, "0")}`,
  amount: (((i % 7) - 3) * 100 + 12.34).toFixed(2),
  description: `LINE ${i + 1}`,
  payee: "",
  reference: "",
  status: "uncoded",
  reconciled: false,
  match: null,
}));

async function mockPage(page: Page, state: { enabled: boolean; left: Line[]; posts: unknown[] }) {
  await mockCsrf(page);
  await page.route(BASE, (r) => r.fulfill({ json: ACCOUNT }));
  await page.route(`${BASE}/reconcile/settings`, async (r) => {
    if (r.request().method() === "PATCH") {
      state.enabled = Boolean((r.request().postDataJSON() as { enabled?: boolean }).enabled);
    }
    await r.fulfill({
      json: { enabled: state.enabled, opening_balance: "0.00", opening_date: null, date_window: 7 },
    });
  });
  await page.route(`${BASE}/reconcile/lines*`, (r) =>
    r.fulfill({
      json: {
        results: state.left,
        counts: {
          reconciled: LINES.length - state.left.length,
          unreconciled: state.left.length,
          total: LINES.length,
        },
      },
    }),
  );
  await page.route(`${BASE}/reconcile/suggestions*`, async (r) => {
    const id = new URL(r.request().url()).searchParams.get("line");
    const line = LINES.find((l) => l.id === id)!;
    const n = LINES.indexOf(line) + 1;
    await r.fulfill({
      json: {
        line,
        suggestions: [
          {
            kind: "ledger",
            score: 98,
            reasons: { amount: 40, date: 30, contact: 15, reference: 13 },
            amount: line.amount,
            date: line.date,
            days_apart: 0,
            ledger_line: {
              ref: `j${n}:2`,
              journal: { id: `j${n}`, number: `JE-${String(n).padStart(6, "0")}` },
              line: 2,
              date: line.date,
              amount: line.amount,
              kind: "spend",
              source: { type: "banking.banktransaction", id: `t${n}` },
              contact: "Northwind Design Ltd.",
              description: `Payment ${n}`,
            },
          },
        ],
      },
    });
  });
  await page.route(`${BASE}/reconcile/match`, async (r) => {
    const body = r.request().postDataJSON() as { statement_lines: string[] };
    state.posts.push(body);
    const done = state.left.filter((l) => body.statement_lines.includes(l.id));
    state.left = state.left.filter((l) => !body.statement_lines.includes(l.id));
    await r.fulfill({
      status: 201,
      json: {
        id: `m-${body.statement_lines[0]}`,
        kind: "one_to_one",
        source: "manual",
        total: done[0]!.amount,
        date: done[0]!.date,
        matched_by: null,
        matched_at: "2026-06-01T12:00:00Z",
        reversed_at: null,
        reason: "",
        statement_lines: done.map((l) => ({ ...l, reconciled: true })),
        ledger_lines: [],
      },
    });
  });
  await page.route(`${BASE}/reconcile/unreconcile`, async (r) => {
    const body = r.request().postDataJSON() as { match: string; reason: string };
    state.posts.push(body);
    const id = body.match.slice(2);
    state.left = LINES.filter((l) => l.id === id || state.left.includes(l));
    await r.fulfill({ json: { id: body.match, reversed_at: "2026-06-01T12:01:00Z" } });
  });
}

test("50 of 52 lines reconciled with the keyboard only", async ({ page }) => {
  const state = { enabled: true, left: [...LINES], posts: [] as unknown[] };
  await mockPage(page, state);
  await page.goto(`/o/${ORG}/banking/${ID}/reconcile`);
  await expect(page.getByRole("heading", { name: "Reconcile Business Chequing" })).toBeVisible();
  await expect(
    page.getByText(
      "Reconciliation is optional: it never blocks posting, reports, payroll or payments.",
    ),
  ).toBeVisible();
  await expect(page.getByText("0 of 52 lines reconciled")).toBeVisible();
  await expectAccessible(page);

  await page.keyboard.press("j");
  await page.keyboard.press("k");
  for (let done = 1; done <= 50; done += 1) {
    await expect(page.getByRole("radio", { checked: true })).toContainText(
      `JE-${String(done).padStart(6, "0")}`,
    );
    await page.keyboard.press("Enter");
    await expect(page.getByText(`${done} of 52 lines reconciled`)).toBeVisible();
  }
  expect(state.posts).toHaveLength(50);
  await expect(page.getByText("Matched to JE-000050")).toBeVisible();

  await page.keyboard.press("Control+z");
  await expect(page.getByText("49 of 52 lines reconciled")).toBeVisible();
  expect(state.posts.at(-1)).toEqual({ match: `m-${LINES[49]!.id}`, reason: "Undone" });
});

test("hidden when the account has reconciliation off", async ({ page }) => {
  const state = { enabled: false, left: [...LINES], posts: [] as unknown[] };
  await mockPage(page, state);
  await page.goto(`/o/${ORG}/banking/${ID}/reconcile`);
  await expect(page.getByRole("heading", { name: "This account isn't reconciled" })).toBeVisible();
  await expect(page.getByRole("tab")).toHaveCount(0);
  await expectAccessible(page);
});
