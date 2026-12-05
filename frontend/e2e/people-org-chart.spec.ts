import { expect, test } from "@playwright/test";

import { ORG } from "../src/people/fixtures";
import { sampleNodes } from "../src/people/orgChartLayout";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

/**
 * M-02-T10 acceptance (mocked org-chart endpoint): a 500-node chart renders in under 2 s; zoom,
 * search and the list view work.
 */
test("org chart: 500 people in < 2 s; zoom, search, list view", async ({ page }) => {
  await mockWorkers(page);
  let answered = 0;
  await page.route(`**/api/v1/o/${ORG}/people/org-chart*`, (route) => {
    answered = Date.now();
    return route.fulfill({
      json: { date: "2026-12-05", nodes: sampleNodes(500), tracking_options: [] },
    });
  });
  await page.goto(`/o/${ORG}/people/org-chart`);
  await expect(page.getByRole("region", { name: /500 people/ })).toBeVisible();
  await expect(page.locator("[data-card]")).toHaveCount(500);
  expect(Date.now() - answered).toBeLessThan(2000);
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect(page.locator("[data-zoom]")).toHaveAttribute("data-zoom", "1.2");
  await page.getByLabel("Find a person or position").fill("Person 321");
  await expect(page.getByRole("button", { name: /^Person 321,/ })).toHaveAttribute(
    "aria-current",
    "true",
  );
  await page.getByRole("button", { name: "List" }).click();
  await expect(page.getByRole("navigation", { name: "List" })).toBeVisible();
  await expectAccessible(page);
});
