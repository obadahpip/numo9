import { expect, test } from "@playwright/test";

import { ORG, YEAR, computation } from "../src/tax/corporate/fixtures";
import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * G-08-T17 — rates admin on a mocked API (server side: backend/tests/test_corptax_rates_admin.py,
 * which proves on the real computation that a rate effective next year leaves this year's version
 * unchanged): the platform owner adds Ontario 2.0 % from 1 Jan 2027 with "End the open rate the
 * day before"; the July 2026 row then ends on 31 Dec 2026; the 2026 computation still shows
 * Ontario 4,583.01.
 */
const RATES = "**/api/v1/platform/tax/corporate-rates";

const row = (id: number, rate: string, from: string, to: string | null) => ({
  id,
  jurisdiction: "ON",
  jurisdiction_label: "Ontario",
  rate_type: "small_business",
  rate_type_label: "Small business rate",
  rate,
  business_limit: "500000.00",
  effective_from: from,
  effective_to: to,
  source: "KPMG CCPC rates 2026",
  note: "",
  client_confirmed: false,
});

test("a rate effective next year leaves the current computation unchanged", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/api/v1/platform/me", (route) =>
    route.fulfill({
      json: {
        id: "u",
        name: "Owner",
        email: "o@numo9.ca",
        permissions: ["platform.tax_rates.manage"],
      },
    }),
  );
  let rows = [row(20, "3.2", "2026-01-01", "2026-06-30"), row(21, "2.2", "2026-07-01", null)];
  const sent: Record<string, unknown>[] = [];
  await page.route("**/api/v1/platform/tax/corporate-rate-proposals", (route) =>
    route.fulfill({ json: { proposals: [] } }),
  );
  await page.route(RATES, async (route) => {
    if (route.request().method() === "POST") {
      sent.push(jsonBody(route));
      rows = [
        rows[0]!,
        { ...rows[1]!, effective_to: "2026-12-31" },
        row(30, "2", "2027-01-01", null),
      ];
      return route.fulfill({ status: 201, json: rows[2] });
    }
    return route.fulfill({ json: { rates: rows, pending_proposals: 0 } });
  });
  await page.goto("/console/tax-rates");
  const form = page.getByTestId("rate-form");
  await form.getByLabel("Rate (%)").fill("2");
  await form.getByLabel("Business limit (small business only)").fill("500000");
  await form.getByLabel("Effective from").fill("2027-01-01");
  await expect(
    form.getByRole("checkbox", { name: "End the open rate the day before" }),
  ).toBeChecked();
  await form.getByRole("button", { name: "Add rate" }).click();
  await expect(page.getByRole("status")).toContainText("Rate added: ON 2 % from 1 Jan 2027.");
  const table = page.getByTestId("rates-table");
  await expect(table.locator("[data-rate='ON-small_business-2026-07-01']")).toContainText(
    "31 Dec 2026",
  );
  await expect(table.locator("[data-rate='ON-small_business-2027-01-01']")).toContainText("Open");
  expect(sent[0]).toMatchObject({ effective_from: "2027-01-01", end_previous: true });
  await expectAccessible(page);
  // The 2026 computation is unchanged (the server recomputes the same version).
  await page.route(`**/api/v1/o/${ORG}/tax/corporate/${YEAR}`, (route) =>
    route.fulfill({ json: computation() }),
  );
  await page.goto(`/o/${ORG}/tax/corporate/${YEAR}`);
  await expect(page.getByTestId("corporate-step-6")).toHaveText("$4,583.01");
  await expect(page.getByTestId("corporate-stale")).toHaveCount(0);
});
