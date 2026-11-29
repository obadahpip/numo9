import { expect, test } from "@playwright/test";

import {
  OPTIONS,
  invoiceReminders,
  ORG,
  SCHEDULE_ID,
  preview,
  schedule,
  step,
} from "../src/sales/reminders/fixtures";
import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";
import { INVOICE, ORG as INVOICE_ORG, mockRevisions } from "./invoice-revisions-fixtures";

/**
 * D-07-T10 — the reminder timeline editor: adding a −7 step (before the due date) and saving
 * takes well under 30 seconds; the step's preview renders with a real invoice.
 * D-07-T11 — the invoice's reminder log shows each reminder sent or skipped, with the reason;
 * Pause reminders and Mark as disputed change it in place.
 * Server side: backend/tests/test_reminders_api.py; Vitest: src/sales/reminders/*.test.tsx.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("add a −7 step in under 30 seconds", async ({ page }) => {
  await mockCsrf(page);
  let current = schedule();
  let saved: { offset_days: number }[] = [];
  await page.route(`**/api/v1/o/${ORG}/reminders/schedules`, (r) =>
    r.fulfill({ json: { results: [current], options: OPTIONS } }),
  );
  await page.route(`**/api/v1/o/${ORG}/reminders/schedules/${SCHEDULE_ID}`, (r) => {
    const body = jsonBody(r) as { steps: { offset_days: number }[] };
    saved = body.steps;
    current = schedule({ steps: body.steps.map((s) => step(s.offset_days)) });
    return r.fulfill({ json: { ...current, options: OPTIONS } });
  });
  await page.route(`**/api/v1/o/${ORG}/reminders/preview?*`, (r) => {
    const query = new URL(r.request().url()).searchParams;
    return r.fulfill({
      json: preview(Number(query.get("offset_days")), query.get("template") ?? ""),
    });
  });

  await page.goto(`/o/${ORG}/sales/reminders`);
  await expect(page.getByRole("heading", { name: "Invoice reminders" })).toBeVisible();
  const started = Date.now();
  await page.getByRole("spinbutton", { name: "Days" }).fill("7");
  await page.getByRole("combobox", { name: "When" }).selectOption("before");
  await page.getByRole("button", { name: "Add step" }).click();
  await expect(
    page.getByRole("slider", { name: "Step: 7 days before the due date" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Save schedule" }).click();
  await expect(page.getByText("Schedule saved.")).toBeVisible();
  expect(Date.now() - started).toBeLessThan(30_000);
  expect(saved.map((s) => s.offset_days)).toEqual([-7, 0, 7, 14, 30]);

  const panel = page.getByRole("region", { name: "Preview: 7 days before the due date" });
  await expect(panel.getByText("With invoice INV-0042 for Maple Dental")).toBeVisible();
  await expectAccessible(page);
});

test("the invoice's reminder log shows sent and skipped with the reason", async ({ page }) => {
  await mockCsrf(page);
  await mockRevisions(page);
  let state = invoiceReminders({ invoice: { id: INVOICE, number: "101" } });
  await page.route(`**/api/v1/o/${INVOICE_ORG}/invoices/${INVOICE}/reminders`, (r) =>
    r.fulfill({ json: state }),
  );
  await page.route(`**/api/v1/o/${INVOICE_ORG}/invoices/${INVOICE}/reminders/pause`, (r) => {
    const paused = Boolean(jsonBody(r).paused);
    state = { ...state, paused, eligible: !paused, reason: paused ? "paused" : "" };
    return r.fulfill({ json: state });
  });
  await page.route(`**/api/v1/o/${INVOICE_ORG}/invoices/${INVOICE}/dispute`, (r) => {
    const body = jsonBody(r) as { disputed: boolean; reason: string };
    state = {
      ...state,
      disputed: body.disputed,
      dispute_reason: body.reason,
      disputed_at: "2026-07-16T15:00:00Z",
      eligible: false,
      reason: "disputed",
    };
    return r.fulfill({ json: state });
  });
  await page.goto(`/o/${INVOICE_ORG}/sales/invoices/${INVOICE}`);
  const panel = page.locator("[data-invoice-reminders]");
  const log = panel.getByRole("table", { name: "Reminder log" });
  await expect(log.locator('[data-log-status="sent"]')).toContainText("ap@mapledental.ca");
  await expect(log.locator('[data-log-status="skipped"] [data-log-outcome]')).toHaveText(
    "Skipped: less than the step's minimum is owing",
  );
  await panel.getByRole("button", { name: "Pause reminders" }).click();
  await expect(panel.getByText("Reminders paused")).toBeVisible();
  await panel.getByRole("button", { name: "Mark as disputed" }).click();
  await panel.getByRole("textbox", { name: "What does the customer dispute?" }).fill("Damaged");
  await panel.getByRole("button", { name: "Save dispute" }).click();
  await expect(panel.getByText(/Disputed since .*: Damaged/)).toBeVisible();
  await expectAccessible(page);
});
