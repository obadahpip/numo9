import { expect, test } from "@playwright/test";

import { ORG, POSITIONS, WORKER_ID } from "../src/people/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

/** M-02-T11 acceptance (mocked API): the assignment panel's history shows effective dates. */
test("assignment panel: current position and history with effective dates", async ({ page }) => {
  await mockWorkers(page);
  await page.route(`**/api/v1/o/${ORG}/people/positions*`, (route) =>
    route.fulfill({ json: { results: POSITIONS } }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/assignments*`, (route) =>
    route.fulfill({
      json: {
        results: [
          {
            id: "a1",
            worker: { id: WORKER_ID, name: "Maya Chen" },
            position: {
              id: "p1",
              title: "Operations manager",
              department: "OPS",
              department_name: "Operations",
            },
            manager: { id: "dana", name: "Dana Owen" },
            primary: true,
            effective_from: "2026-07-01",
            effective_to: null,
          },
          {
            id: "a3",
            worker: { id: WORKER_ID, name: "Maya Chen" },
            position: {
              id: "p3",
              title: "Warehouse lead",
              department: "WHS",
              department_name: "Warehouse",
            },
            manager: null,
            primary: true,
            effective_from: "2024-03-04",
            effective_to: "2026-06-30",
          },
        ],
      },
    }),
  );
  await page.goto(`/o/${ORG}/people/employees/${WORKER_ID}`);
  await page.keyboard.press("Alt+2");
  await expect(page.getByText("Operations manager · Operations (OPS)")).toBeVisible();
  const history = page.locator("[data-assignment-history]");
  await expect(history.getByText("1 Jul 2026")).toBeVisible();
  await expect(history.getByText("30 Jun 2026")).toBeVisible();
  await expectAccessible(page);
});
