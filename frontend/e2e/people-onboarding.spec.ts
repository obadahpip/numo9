import { expect, test, type Page } from "@playwright/test";

import type { Checklist } from "../src/people/onboarding/api";
import { CHECKLIST, checklist, ORG, WORKER_ID } from "../src/people/onboarding/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

/** The checklists API on one onboarding checklist whose tasks can be completed. */
async function mockChecklist(page: Page) {
  let current: Checklist = checklist();
  await page.route(`**/api/v1/o/${ORG}/people/checklists?*`, (route) =>
    route.fulfill({ json: { results: [current] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/checklists/${CHECKLIST}**`, (route) => {
    if (route.request().method() === "POST") {
      const code = route.request().url().split("/items/")[1];
      const items = current.items.map((i) =>
        i.code === code ? { ...i, status: "done" as const, overdue: false } : i,
      );
      current = checklist({ items });
    }
    return route.fulfill({ json: current });
  });
}

/**
 * M-04-T11 acceptance (mocked APIs): on the profile's Onboarding tab, completing a task updates
 * the completion percentage at once (bar and sentence), announced in the live region; axe clean.
 */
test("onboarding checklist: completion % updates live", async ({ page }) => {
  await mockWorkers(page);
  await mockChecklist(page);
  await page.goto(`/o/${ORG}/people/employees/${WORKER_ID}?tab=onboarding`);
  await expect(page.getByRole("progressbar", { name: "Tasks complete: 1 of 4." })).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Complete “Signed offer letter on file”" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Mark as done" }).click();
  await expect(page.getByText("Tasks complete: 2 of 4. (50%)")).toBeVisible();
  await expect(page.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50");
});
