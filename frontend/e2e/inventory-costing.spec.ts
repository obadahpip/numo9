import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * H-05 costing screens on a mocked API: the inventory settings costing card (T13 — method, location
 * costing, fiscal-year start, the server's refusal as sent, scheduled change and history) and the
 * landed-cost dialog on a posted bill's line (T14 — receipts, basis, preview from the API, apply).
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory`;

const settings = (over: Record<string, unknown> = {}) => ({
  current: {
    method: "average",
    method_label: "Moving average",
    per_location: false,
    effective_from: null,
  },
  scheduled: [],
  history: [],
  fiscal_year_starts: ["2026-01-01", "2027-01-01"],
  latest_movement: "2025-12-30",
  ...over,
});

async function mockSettings(page: Page) {
  await mockCsrf(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/costing-settings`, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: settings() });
    sent.push(jsonBody(route));
    if (sent.length === 1) {
      return route.fulfill({
        status: 400,
        json: {
          code: "inventory.costing.movements_after",
          field: "effective_from",
          detail:
            "Stock movements are already dated 2 Mar 2026, on or after 1 Jan 2026: they were costed with the current method. Choose a fiscal-year start after 2 Mar 2026.",
        },
      });
    }
    const fifo = {
      method: "fifo",
      method_label: "FIFO (first in, first out)",
      per_location: true,
      effective_from: "2027-01-01",
    };
    return route.fulfill({
      json: settings({
        scheduled: [fifo],
        history: [{ ...fifo, set_by: "Dana Lee", set_at: "2026-11-28T10:00:00Z", in_force: false }],
      }),
    });
  });
  return sent;
}

test("costing card: choose FIFO per location from a fiscal-year start; refusal shown", async ({
  page,
}) => {
  const sent = await mockSettings(page);
  await page.goto(`/o/${ORG}/inventory/settings`);
  const card = page.locator("[data-costing-card]");
  await expect(card.getByRole("heading", { name: "Costing" })).toBeVisible();
  await expect(card.locator("[data-costing-summary]")).toContainText(
    "In force: Moving average, organisation-wide.",
  );
  await card.getByRole("radio", { name: /FIFO/ }).click();
  await card.getByRole("checkbox", { name: /Cost each location separately/ }).click();
  await card.getByLabel("Effective from").selectOption("2026-01-01");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("alert")).toContainText(
    "Choose a fiscal-year start after 2 Mar 2026",
  );
  expect(sent[0]).toEqual({ method: "fifo", per_location: true, effective_from: "2026-01-01" });
  await card.getByLabel("Effective from").selectOption("2027-01-01");
  await card.getByRole("button", { name: "Save" }).click();
  await expect(card.getByRole("status")).toHaveText("Costing change saved.");
  await expect(card.locator("[data-costing-summary]")).toContainText(
    "Scheduled: FIFO (first in, first out), per location from 2027-01-01.",
  );
  await expect(page.locator("[data-costing-history]")).toContainText("scheduled · Dana Lee");
  await expectAccessible(page);
});
