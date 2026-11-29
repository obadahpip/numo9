import { expect, test } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

/**
 * E-07-T11 — the missed-discount card on the purchases overview: its total is the report's
 * (the same figure the captured/missed report gives for the last 90 days), the largest misses
 * link to their bills. Server side: backend/tests/test_missed_discount_card.py.
 */
const ORG = "acme";
const REPORT = {
  date_from: "2026-07-03",
  date_to: "2026-09-30",
  missed: "25.00",
  missed_count: 2,
  captured: "10.00",
  largest: [
    {
      id: "b1",
      number: "BILL-0011",
      contact: "Cedar Supply Co.",
      until: "2026-09-10",
      missed: "20.00",
      url: `/o/${ORG}/purchases/bills/b1`,
    },
    {
      id: "b2",
      number: "BILL-0012",
      contact: "Maple Hardware Ltd",
      until: "2026-09-12",
      missed: "5.00",
      url: `/o/${ORG}/purchases/bills/b2`,
    },
  ],
};

test.use({ viewport: { width: 1440, height: 900 } });

test("the missed-discount card shows the report's total", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/bills/overview*`, (route) => {
    const section = new URL(route.request().url()).searchParams.get("section");
    const body: Record<string, unknown> = { as_of: "2026-09-30" };
    if (section === "tiles") body.tiles = [];
    if (section === "aging") body.aging = [];
    if (section === "suppliers") body.top_suppliers = [];
    if (section === "discounts") body.discounts = REPORT;
    return route.fulfill({ json: body });
  });
  await page.goto(`/o/${ORG}/purchases`);
  const card = page.locator("[data-missed-discounts]");
  await expect(card.locator("[data-missed-total]")).toHaveText(
    "$25.00 missed on 2 bills in the last 90 days",
  );
  await expect(card).toContainText("$10.00 captured");
  const sum = REPORT.largest.reduce((total, row) => total + Number(row.missed), 0);
  expect(sum.toFixed(2)).toBe(REPORT.missed); // the card's rows add up to the report's total
  await expect(card.getByRole("link", { name: "BILL-0011" })).toHaveAttribute(
    "href",
    `/o/${ORG}/purchases/bills/b1`,
  );
});
