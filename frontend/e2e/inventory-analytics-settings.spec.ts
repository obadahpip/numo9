import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * H-10-T09 — the Analytics card of the inventory settings on a mocked API: the ABC and movement
 * thresholds, the default window and the stock-out option; the server's refusal beside the field
 * it names; the saved change and its audit trail (History drawer with the before → after values);
 * axe on the page and the drawer.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const DEFAULTS = {
  id: null,
  abc_a: "80.00",
  abc_b: "15.00",
  abc_c: "5.00",
  dead_days: 180,
  slow_cover_days: 180,
  fast_cover_days: 30,
  window: 90,
  exclude_stockouts: false,
};

async function mockPage(page: Page): Promise<Record<string, unknown>[]> {
  await mockCsrf(page);
  // The neighbour cards of the settings page.
  await page.route(`${API}/inventory/costing-settings`, (r) =>
    r.fulfill({
      json: {
        current: { method: "average", method_label: "Moving average", per_location: false,
          effective_from: null },
        scheduled: [], history: [], fiscal_year_starts: ["2027-01-01"], latest_movement: null,
      },
    }),
  ); // prettier-ignore
  await page.route(`${API}/inventory/tracking-settings`, (r) =>
    r.fulfill({ json: { expired_policy: "warn", expiry_alert_days: 30 } }),
  );
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/inventory/analytics/settings`, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: DEFAULTS });
    const body = jsonBody(route);
    sent.push(body);
    if (Number(body.fast_cover_days) >= Number(body.slow_cover_days)) {
      return route.fulfill({
        status: 400,
        json: {
          code: "inventory.analytics.movement_thresholds",
          field: "fast_cover_days",
          detail: "Fast (200 days) must be below Slow (180 days).",
        },
      });
    }
    return route.fulfill({ json: { ...DEFAULTS, ...body, id: "set-1" } });
  });
  await page.route(`${API}/audit/records/inventory.AnalyticsSettings/set-1*`, (r) =>
    r.fulfill({
      json: {
        record: { type: "inventory.AnalyticsSettings", type_label: "Analytics settings",
          id: "set-1", label: "Analytics settings" },
        results: [
          {
            id: "ev-1", at: "2026-12-03T15:04:00-05:00", action: "inventory.analyticssettings.created",
            action_label: "Created", verb: "created",
            actor: { kind: "user", label: "Dana Lee",
              user: { id: "u1", name: "Dana Lee", email: "dana@maple.ca" }, impersonator: null },
            record: { type: "inventory.AnalyticsSettings", type_label: "Analytics settings",
              id: "set-1", label: "Analytics settings" },
            changes: [
              { field: "dead_days", label: "dead: days without a sale", old: null, new: 120,
                masked: false },
              { field: "window", label: "default analysis window (days)", old: null, new: 30,
                masked: false },
            ],
            meta: {}, ip: null, device: "", request_id: "r1", batch_id: null,
            is_batch_summary: false,
          },
        ],
        next: null,
        viewer: { locale: "en-CA", time_format: "12h", time_zone: "America/Toronto" },
      },
    }),
  ); // prettier-ignore
  return sent;
}

test("analytics settings: thresholds, refusal beside the field, audited save", async ({ page }) => {
  const sent = await mockPage(page);
  await page.goto(`/o/${ORG}/inventory/settings`);
  const card = page.locator("[data-analytics-settings]");
  await expect(card.getByRole("heading", { name: "Analytics" })).toBeVisible();
  await expect(card.getByTestId("abc-c")).toHaveText("Class C %: 5 (the rest)");
  await expect(card.getByRole("radio", { name: "90 days" })).toBeChecked();
  await expect(card.getByRole("button", { name: "History" })).toHaveCount(0); // nothing saved yet
  await expectAccessible(page);

  const fast = card.getByLabel("Fast: cover at most (days, while selling)");
  await fast.fill("200");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("alert")).toHaveText(
    "Fast (200 days) must be below Slow (180 days).",
  );
  await expect(fast).toHaveAttribute("aria-invalid", "true");

  await fast.fill("20");
  await card.getByLabel("Dead: no sale for (days, while stock is on hand)").fill("120");
  await card.getByRole("radio", { name: "30 days" }).click();
  await card.getByRole("checkbox", { name: "Exclude stock-out days by default" }).click();
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("status")).toHaveText("Saved. The change is in the audit log.");
  expect(sent.at(-1)).toEqual({
    abc_a: "80.00",
    abc_b: "15.00",
    dead_days: 120,
    slow_cover_days: 180,
    fast_cover_days: 20,
    window: 30,
    exclude_stockouts: true,
  });

  // The change's audit trail.
  await card.getByRole("button", { name: "History" }).click();
  const drawer = page.getByRole("dialog", { name: /Analytics/ });
  await expect(drawer).toContainText("Dana Lee");
  await expect(drawer).toContainText("dead: days without a sale");
  await expect(drawer).toContainText("120");
  await expectAccessible(page);
});
