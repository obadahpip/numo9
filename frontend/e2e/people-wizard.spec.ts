import { expect, test } from "@playwright/test";

import { ORG, WORKER_ID, worker } from "../src/people/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

/**
 * M-01-T14: an Ontario employee added through the four wizard steps by keyboard (mocked workers
 * API). The plan's acceptance — "ON employee added in < 3 min in a usability test" — is a
 * moderated session with payroll officers (Phase 3 plan §3.6); this spec checks the flow itself
 * and that it needs no more than the essentials.
 */
test("add-employee wizard: Ontario employee in four steps", async ({ page }) => {
  await mockWorkers(page);
  await page.route(`**/api/v1/o/${ORG}/people/workers`, (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 201, json: worker({ status: "draft" }) })
      : route.fallback(),
  );
  await page.route("**/api/v1/invitations", (route) => route.fulfill({ status: 201, json: {} }));
  await page.goto(`/o/${ORG}/people/employees/new`);
  await page.getByLabel("Legal first name").fill("Maya");
  await page.getByLabel("Legal last name").fill("Chen");
  await page.getByLabel("Email").fill("maya.chen@mapleandpine.ca");
  await page.getByLabel("Province of employment").selectOption("ON");
  await page.getByLabel("Hire date").fill("2026-12-07");
  await page.getByLabel("SIN").fill("046454286");
  await expect(page.getByLabel("SIN")).toHaveValue("046 454 286");
  await expectAccessible(page);
  await page.keyboard.press("Enter");
  await expect(page.getByText(/claim code 1/)).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Skip" }).click();
  await page.getByRole("button", { name: "Add employee" }).click();
  await expect(page).toHaveURL(new RegExp(`/people/employees/${WORKER_ID}$`));
});
