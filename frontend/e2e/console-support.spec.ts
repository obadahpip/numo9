import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf, mockPlatformMe } from "./auth-helpers";

/**
 * T-05H-T09 — Console › Support: a breaching ticket is shown red (and says "Breached"), the SLA
 * dashboard KPIs are computed (fixtures in the API's shape; the KPI arithmetic is tested in
 * backend/tests/test_support_console.py), and A acknowledges the selected ticket.
 */
const clock = (state: string) => ({
  due: "2026-11-09T21:00:00Z",
  state,
  remaining_hours: null,
  business_hours: true,
});
const row = (number: number, state: string, title: string, acknowledged: string | null = null) => ({
  id: `t-${number}`,
  number,
  source: "in_app",
  kind: "defect",
  severity: "sev-2",
  module: "payroll",
  title,
  status: acknowledged ? "acknowledged" : "received",
  organisation: { id: "o-1", name: "Maple Bakery Inc." },
  github_number: number + 100,
  github_url: `https://github.com/numo9/numo9/issues/${number + 100}`,
  sync_state: "synced",
  has_screenshot: false,
  reported_at: "2026-11-06T21:00:00Z",
  acknowledged_at: acknowledged,
  resolved_at: null,
  sla: {
    state,
    acknowledge_by: "2026-11-09T21:00:00Z",
    workaround_by: null,
    resolve_by: "2026-11-13T21:00:00Z",
    clocks: { acknowledge: clock(state) },
    holidays_checked: true,
  },
});
const dashboard = {
  since: "2026-10-21T00:00:00Z",
  generated_at: "2026-11-20T17:00:00Z",
  received: 4,
  open: 2,
  open_by_severity: { "sev-1": 0, "sev-2": 2, "sev-3": 0, "sev-4": 0 },
  breached: 1,
  at_risk: 0,
  acknowledge: { due: 4, on_time: 3, compliance: 0.75, median_business_hours: 2 },
  resolve: { due: 2, on_time: 2, compliance: 1, median_business_hours: 20 },
  by_module: [{ module: "payroll", count: 3 }],
};

test("breaching ticket shown red, KPIs, acknowledge with A", async ({ page }) => {
  await mockCsrf(page);
  await mockPlatformMe(page, ["platform.support.view", "platform.support.manage"]);
  let acknowledged: string | null = null;
  await page.route("**/api/v1/platform/support/dashboard*", (r) => r.fulfill({ json: dashboard }));
  await page.route("**/api/v1/platform/support/requests/t-41/acknowledge", (r) => {
    acknowledged = "2026-11-20T17:00:00Z";
    return r.fulfill({ json: row(41, "breached", "Pay run button does nothing", acknowledged) });
  });
  await page.route("**/api/v1/platform/support/requests?*", (r) =>
    r.fulfill({
      json: {
        requests: [
          row(41, "breached", "Pay run button does nothing", acknowledged),
          row(42, "on_track", "Filter not saving"),
        ],
      },
    }),
  );

  await page.goto("/console/support");
  const breaching = page.locator('tr[data-sla="breached"]');
  await expect(breaching).toContainText("Pay run button does nothing");
  await expect(breaching).toContainText("Breached");
  const kpis = page.getByTestId("kpis");
  await expect(kpis).toContainText("75 %");
  await expect(kpis).toContainText("3 of 4");
  await expect(kpis).toContainText("2 business h");
  await expectAccessible(page);

  await page.getByText("Pay run button does nothing").click();
  await page.keyboard.press("a");
  await expect(page.getByText("Ticket #41 acknowledged.")).toBeAttached();
  await expect(page.getByRole("button", { name: "Acknowledge #41" })).toHaveCount(0);
});
