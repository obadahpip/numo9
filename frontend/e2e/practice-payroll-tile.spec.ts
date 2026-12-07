import { expect, test } from "@playwright/test";

import { overview, PRACTICE } from "../src/practicepayroll/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-10-T07 — practice home tile "Payroll due / remittances due". Acceptance: the drill-down lists
 * the organisations. On a mocked API: the tile shows 3 (payroll due 3 · remittances due 2), "Open
 * payroll" opens /p/<practice>/payroll?filter=attention, the page asks the overview and lists
 * exactly the three organisations the tile counts (axe clean). (Tile count = drill-down list is
 * also tested against the real API: backend/tests/test_payroll_practice_widget.py.)
 */
const tileItems = overview()
  .results.filter((row) => row.payroll_due || row.remittance_due)
  .map((row) => ({
    organisation_id: row.organisation.id,
    organisation_name: row.organisation.name,
    state: row.state,
    payroll_due: row.payroll_due,
    remittance_due: row.remittance_due,
    pay_date: row.next?.pay_date ?? null,
    remittance_due_date: row.remittance?.due_date ?? null,
  }));

test("the payroll tile drills down to the organisations it counts", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/api/v1/practice/dashboard?*", (route) =>
    route.fulfill({
      json: {
        practice: { id: PRACTICE, name: "Northfield CPA LLP" },
        scope: "mine",
        scopes: ["mine"],
        widgets: [
          {
            key: "payroll_due",
            title: "Payroll due / remittances due",
            description: "",
            kind: "count",
            status: "ok",
            count: tileItems.length,
            filters: null,
            href: `/p/${PRACTICE}/payroll?filter=attention`,
            items: tileItems,
          },
        ],
      },
    }),
  );
  const overviewRequests: URL[] = [];
  await page.route("**/api/v1/practice/payroll/overview?*", (route) => {
    overviewRequests.push(new URL(route.request().url()));
    return route.fulfill({ json: overview() });
  });

  await page.goto(`/p/${PRACTICE}`);
  const tile = page.locator('[data-widget="payroll_due"]');
  await expect(tile.locator("[data-count]")).toHaveText("3");
  await expect(tile).toContainText("Payroll due 3 · remittances due 2");
  await expectAccessible(page);

  await tile.getByRole("link", { name: "Open payroll: Payroll due / remittances due" }).click();
  await expect(page).toHaveURL(`/p/${PRACTICE}/payroll?filter=attention`);
  await expect(page.getByRole("button", { name: "Needs attention 3" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  const listed = page
    .getByRole("table", { name: "Organisations and their next pay" })
    .getByRole("rowheader");
  await expect(listed).toHaveText(
    tileItems.map(
      (item) => new RegExp(`^${item.organisation_name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`),
    ),
  );
  expect(overviewRequests.at(-1)?.searchParams.get("practice")).toBe(PRACTICE);
  await expectAccessible(page);
});
