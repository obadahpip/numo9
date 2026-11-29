import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * D-07-T12 — the statement run wizard sends 50 statements in one go: the preview lists the 50
 * customers with their amounts, Send starts the background job (more than 20) and the page follows
 * it until all 50 are sent. Server side: backend/tests/test_statement_run.py
 * (test_many_contacts_run_as_a_background_job) and backend/tests/test_reminders_api.py
 * (test_statement_runs_create_preview_send); Vitest: src/sales/statements/*.test.tsx.
 */
const ORG = "acme";
const RUN = "5e5e5e5e-0000-4000-8000-000000000050";

const rows = Array.from({ length: 50 }, (_, i) => ({
  contact: `c0c0c0c0-0000-4000-8000-${String(i + 1).padStart(12, "0")}`,
  name: `Customer ${String(i + 1).padStart(2, "0")} Ltd.`,
  currency: "CAD",
  amount_due: (100 + i).toFixed(2),
  aging: {},
  recipients: [`ap${i + 1}@example.ca`],
  status: "ready",
}));

function run(over: Record<string, unknown> = {}) {
  return {
    id: RUN,
    kind: "outstanding",
    as_at: "2026-07-31",
    period_start: null,
    contacts: [],
    include_zero: false,
    status: "draft",
    status_label: "Draft",
    sent_count: 0,
    skipped_count: 0,
    failed_count: 0,
    job: null,
    run_at: null,
    created_at: "2026-07-31T12:00:00Z",
    ...over,
  };
}

test.use({ viewport: { width: 1440, height: 900 } });

test("bulk send 50 statements", async ({ page }) => {
  await mockCsrf(page);
  let polls = 0;
  let created: Record<string, unknown> = {};
  await page.route(`**/api/v1/o/${ORG}/statement-runs`, (r) => {
    created = jsonBody(r);
    return r.fulfill({ status: 201, json: run({ preview: rows, ready_count: 50 }) });
  });
  await page.route(`**/api/v1/o/${ORG}/statement-runs/${RUN}/send`, (r) => {
    jsonBody(r);
    return r.fulfill({ status: 202, json: run({ status: "running", job: "job-1" }) });
  });
  await page.route(`**/api/v1/o/${ORG}/statement-runs/${RUN}`, (r) => {
    polls += 1;
    const done = polls >= 2;
    return r.fulfill({
      json: run({
        status: done ? "done" : "running",
        sent_count: done ? 50 : 20,
        results: rows.map((row) => ({ ...row, status: "sent" })),
      }),
    });
  });

  await page.goto(`/o/${ORG}/sales/statement-runs`);
  await expect(page.getByRole("heading", { name: "Send statements" })).toBeVisible();
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByText("50 statements ready to send, none skipped.")).toBeVisible();
  await expect(page.locator('[data-run-row="ready"]')).toHaveCount(50);
  expect(created).toMatchObject({ kind: "outstanding", contacts: [], include_zero: false });
  await expectAccessible(page);
  await page.getByRole("button", { name: "Send 50 statements" }).click();
  await expect(page.getByText(/Sending in the background/)).toBeVisible();
  await expect(page.getByText("50 statements sent, none skipped, none failed.")).toBeVisible({
    timeout: 10_000,
  });
  await expect(page.locator('[data-run-row="sent"]')).toHaveCount(50);
});
