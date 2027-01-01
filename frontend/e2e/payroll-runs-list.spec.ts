import { expect, test } from "@playwright/test";

import { runPage, runRow } from "../src/payroll/runs/fixtures";
import { schedule, UPCOMING } from "../src/payroll/schedules/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-02-T19 — the pay-runs list on a mocked API: status chips with counts, a status filter, the
 * status chip of each run in words; Alt+P (quick-create) opens the pay-run wizard. axe clean.
 */
const ORG = "acme";

test("pay runs list: filter by status, then Alt+P opens the wizard", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/views*`, (route) => route.fulfill({ json: [] }));
  await page.route(`**/api/v1/o/${ORG}/payroll/schedules`, (route) =>
    route.fulfill({ json: { results: [schedule()] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/schedules/*/periods*`, (route) =>
    route.fulfill({ json: { results: UPCOMING } }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs?*`, (route) => {
    const url = route.request().url();
    return route.fulfill({
      json: url.includes("status=paid")
        ? runPage([
            runRow({ number: "2026-24", status: "paid", status_label: "Paid", stale: false }),
          ])
        : runPage(),
    });
  });

  await page.goto(`/o/${ORG}/payroll/runs`);
  await expect(page.getByRole("heading", { name: "Pay runs" })).toBeVisible();
  const table = page.getByRole("table", { name: "Pay runs, newest pay date first" });
  await expect(table.getByRole("row")).toHaveCount(4);
  await expect(table.getByRole("row", { name: /2026-25/ })).toContainText("Needs recalculation");
  await expectAccessible(page);

  await page.getByRole("button", { name: "Paid (12)" }).click();
  await expect(page.getByRole("button", { name: "Paid (12)" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(table.getByRole("row")).toHaveCount(2);
  await expect(table.getByRole("row", { name: /2026-24/ })).toContainText("Paid");

  await page.getByRole("heading", { name: "Pay runs" }).click(); // out of any field
  await page.keyboard.press("Alt+p");
  await expect(page).toHaveURL(`/o/${ORG}/payroll/runs/new`);
  await expect(page.getByRole("heading", { name: "New pay run" })).toBeVisible();
});
