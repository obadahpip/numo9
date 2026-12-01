import { expect, test, type Page, type Request } from "@playwright/test";

/**
 * J-02 timesheets on a mocked API: the week grid (T08 — "1:30" and "1.5" both store 90
 * minutes), the timer chip (T09 — a reload keeps the running timer) and the approval inbox (T10 —
 * 50 entries approved in one action). Rules are tested on the real API in
 * backend/tests/test_timesheets_*.
 */
const ORG = "acme";
const RENO = {
  id: "44444444-0000-4000-8000-000000000001",
  code: "RENO-24",
  name: "Kitchen renovation",
};
const DEMO = { id: "55555555-0000-4000-8000-000000000001", name: "Demolition" };
const ALEX = { id: "66666666-0000-4000-8000-000000000001", name: "Alex Morin" };

export const entry = (n: number, over: Record<string, unknown> = {}) => ({
  id: `77777777-0000-4000-8000-${String(n).padStart(12, "0")}`,
  user: ALEX,
  project: RENO,
  task: DEMO,
  date: "2026-11-23",
  minutes: 450,
  duration: "7:30",
  billable: true,
  notes: "",
  rate: "95.00",
  cost_rate: "40.00",
  rate_source: "task",
  amount: "712.50",
  cost: "300.00",
  status: "draft",
  status_label: "Draft",
  running: false,
  timer_started_at: null,
  rejection_reason: "",
  submitted_at: null,
  decided_by: null,
  decided_at: null,
  can_edit: true,
  can_approve: false,
  blocked: "status",
  ...over,
});

export const page$ = (results: unknown[], over: Record<string, unknown> = {}) => ({
  count: results.length,
  page: 1,
  pages: 1,
  page_size: 50,
  counts: { draft: 0, submitted: results.length, approved: 0, rejected: 0, billed: 0 },
  totals: { minutes: 0, billable_minutes: 0, amount: "0.00", cost: "0.00" },
  can_view_all: true,
  can_approve: true,
  can_manage: false,
  results,
  ...over,
});

export async function mockOptions(page: Page) {
  await page.route(`**/api/v1/o/${ORG}/time-entries/options`, (r) =>
    r.fulfill({
      json: {
        projects: [{ ...RENO, status: "active", customer: null, tasks: [DEMO] }],
        people: [],
        me: ALEX,
      },
    }),
  );
}

test("week grid: “1:30” and “1.5” both store 90 minutes (T08)", async ({ page }) => {
  await mockOptions(page);
  await page.route(`**/api/v1/o/${ORG}/timer`, (r) => r.fulfill({ json: { timer: null } }));
  await page.route(`**/api/v1/o/${ORG}/time-entries?*`, (r) =>
    r.fulfill({
      json: page$([entry(1)], {
        counts: { draft: 1, submitted: 0, approved: 0, rejected: 0, billed: 0 },
      }),
    }),
  );
  const cells: Request[] = [];
  await page.route(`**/api/v1/o/${ORG}/time-entries/cell`, (r) => {
    cells.push(r.request());
    const body = r.request().postDataJSON() as { minutes: number };
    return r.fulfill({ json: { minutes: body.minutes, entries: [] } });
  });
  await page.goto(`/o/${ORG}/projects/timesheets?week=2026-11-23`);
  const tue = page.getByRole("textbox", { name: /RENO-24 · Demolition, Tuesday, Nov 24/ });
  await tue.fill("1:30");
  await tue.press("Tab");
  await expect(page.getByRole("textbox", { name: /Wednesday, Nov 25/ })).toBeFocused();
  const wed = page.getByRole("textbox", { name: /RENO-24 · Demolition, Wednesday, Nov 25/ });
  await wed.fill("1.5");
  await wed.press("Tab");
  await expect.poll(() => cells.length).toBe(2);
  expect(cells.map((c) => (c.postDataJSON() as { minutes: number }).minutes)).toEqual([90, 90]);
});

test("timer chip: a reload keeps the running timer (T09)", async ({ page }) => {
  await mockOptions(page);
  const timer = {
    id: "88888888-0000-4000-8000-000000000001",
    started_at: "2026-11-23T14:00:00+00:00",
    elapsed_seconds: 5050,
    date: "2026-11-23",
    time_zone: "America/Toronto",
    project: RENO,
    task: DEMO,
    billable: true,
    notes: "",
    days: [{ date: "2026-11-23", minutes: 85 }],
    overnight: false,
  };
  await page.route(`**/api/v1/o/${ORG}/timer`, (r) => r.fulfill({ json: { timer } }));
  await page.route(`**/api/v1/o/${ORG}/time-entries?*`, (r) => r.fulfill({ json: page$([]) }));
  await page.goto(`/o/${ORG}/projects/timesheets`);
  await expect(page.getByRole("timer", { name: /Timer on RENO-24/ })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("timer", { name: /Timer on RENO-24: 1:24:/ })).toBeVisible();
  // Another page shows the same chip: it lives in the top bar.
  await page.goto(`/o/${ORG}/projects`);
  await expect(page.getByRole("timer", { name: /Timer on RENO-24/ })).toBeVisible();
});

test("approval inbox: 50 entries approved in one action (T10)", async ({ page }) => {
  const rows = Array.from({ length: 50 }, (_, i) =>
    entry(i + 1, {
      minutes: 30,
      duration: "0:30",
      status: "submitted",
      status_label: "Submitted",
      can_edit: false,
      can_approve: true,
      blocked: null,
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/timer`, (r) => r.fulfill({ json: { timer: null } }));
  await page.route(`**/api/v1/o/${ORG}/time-entries?*`, (r) => r.fulfill({ json: page$(rows) }));
  const approvals: Request[] = [];
  await page.route(`**/api/v1/o/${ORG}/time-entries/approve`, (r) => {
    approvals.push(r.request());
    return r.fulfill({ json: { approved: 50, minutes: 1500, entries: rows, skipped: [] } });
  });
  await page.goto(`/o/${ORG}/projects/time-approvals`);
  await page.getByRole("checkbox", { name: "Select every entry on the page" }).click();
  await expect(page.getByRole("region", { name: "50 selected · 25:00 h" })).toBeVisible();
  await page.getByRole("button", { name: "Approve 50" }).click();
  await expect(page.getByRole("status").filter({ hasText: "50 entries approved." })).toBeVisible();
  expect(approvals).toHaveLength(1);
  expect((approvals[0]!.postDataJSON() as { ids: string[] }).ids).toHaveLength(50);
});
