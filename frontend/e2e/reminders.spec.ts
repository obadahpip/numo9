import { expect, test } from "@playwright/test";

import {
  OPTIONS,
  ORG,
  SCHEDULE_ID,
  preview,
  schedule,
  step,
} from "../src/sales/reminders/fixtures";
import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * D-07-T10 — the reminder timeline editor: adding a −7 step (before the due date) and saving
 * takes well under 30 seconds; the step's preview renders with a real invoice. Server side:
 * backend/tests/test_reminders_api.py (test_schedule_steps_edit_keeps_ids); Vitest:
 * src/sales/reminders/ReminderTimelineEditor.test.tsx.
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
