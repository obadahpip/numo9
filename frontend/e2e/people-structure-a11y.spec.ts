import { expect, test } from "@playwright/test";

import { DEPARTMENTS, ORG, POSITIONS, WORKER_ID } from "../src/people/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

/**
 * M-02-T12 acceptance (mocked API): axe finds no serious violations on the department tree, the
 * org chart (chart and list views) and the profile's assignment panel; the list view is
 * reachable by keyboard.
 */
test("people structure screens: axe clean; org chart list view by keyboard", async ({ page }) => {
  await mockWorkers(page);
  await page.route(`**/api/v1/o/${ORG}/people/departments*`, (route) =>
    route.fulfill({ json: { results: DEPARTMENTS } }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/positions*`, (route) =>
    route.fulfill({ json: { results: POSITIONS } }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/assignments*`, (route) =>
    route.fulfill({ json: { results: [] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/org-chart*`, (route) =>
    route.fulfill({
      json: {
        date: "2026-12-05",
        nodes: [
          {
            id: "dana",
            name: "Dana Owen",
            title: "Owner",
            department: "OPS",
            department_name: "Operations",
            manager: null,
            secondary_managers: [],
            url: `/o/${ORG}/people/employees/dana`,
          },
        ],
        tracking_options: [],
      },
    }),
  );
  await page.goto(`/o/${ORG}/people/departments`);
  await expect(page.getByRole("tree", { name: "Departments" })).toBeVisible();
  await expectAccessible(page);
  await page.goto(`/o/${ORG}/people/org-chart`);
  await expect(page.getByRole("region", { name: /1 person/ })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "List" }).focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("navigation", { name: "List" })).toBeVisible();
  await expectAccessible(page);
  await page.goto(`/o/${ORG}/people/employees/${WORKER_ID}`);
  await page.keyboard.press("Alt+2");
  await expect(page.locator("[data-assignment-panel]")).toBeVisible();
  await expectAccessible(page);
});
