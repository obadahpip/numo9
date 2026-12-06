import { expect, test } from "@playwright/test";

import { draftRun, preflight, preflightClear, RUN_ID } from "../src/payroll/runs/fixtures";
import { schedule, UPCOMING } from "../src/payroll/schedules/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-02-T15 — pay-run wizard step 1 on a mocked API: a new regular run for the next period (pay
 * date explained), created, then its pre-flight checklist — a blocking check disables Next with the
 * reason beside it; once fixed and re-run, Next opens Hours & earnings. axe clean.
 */
const ORG = "org-1";

test("step 1: a blocking pre-flight check disables Next with the reason", async ({ page }) => {
  await mockCsrf(page);
  let fixed = false;
  await page.route(`**/api/v1/o/${ORG}/payroll/schedules`, (route) =>
    route.fulfill({ json: { results: [schedule()] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/schedules/*/periods*`, (route) =>
    route.fulfill({ json: { results: UPCOMING } }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs`, (route) =>
    route.fulfill({ status: 201, json: draftRun() }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}/preflight`, (route) =>
    route.fulfill({ json: fixed ? preflightClear() : preflight() }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}/lines`, (route) =>
    route.fulfill({
      json: {
        run: { id: RUN_ID, number: "2026-25", status: "draft", stale: false, editable: true },
        lines: [],
        totals: {
          gross: "0.00",
          employee_deductions: "0.00",
          employer_contributions: "0.00",
          net: "0.00",
        },
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}`, (route) =>
    route.fulfill({ json: draftRun() }),
  );

  await page.goto(`/o/${ORG}/payroll/runs/new`);
  await expect(page.getByRole("heading", { name: "New pay run" })).toBeVisible();
  await expect(page.getByLabel("Pay schedule")).toHaveValue(schedule().id ?? "");
  await expect(page.locator("[data-pay-date-info]")).toContainText("Pay date");
  await page.getByRole("button", { name: "Create draft run" }).click();

  await page.waitForURL(`**/o/${ORG}/payroll/runs/${RUN_ID}`);
  const checklist = page.getByRole("region", { name: "Pre-flight checks" });
  await expect(checklist.getByText("2 items to fix · 2 worth a look")).toBeVisible();
  await expect(checklist.locator('[data-severity="fix"]')).toHaveCount(2);
  await expect(
    checklist.getByRole("link", { name: "Open Tax (TD1) tab: Ryan O'Connor" }),
  ).toHaveAttribute("href", /tab=tax&return=/);
  const next = page.getByRole("button", { name: "Hours & earnings ›" });
  await expect(next).toBeDisabled();
  await expect(page.locator("[data-next-reason]")).toHaveText("Fix 2 items before continuing");
  await expectAccessible(page);

  fixed = true;
  await checklist.getByRole("button", { name: "Run the checks again" }).click();
  await expect(next).toBeEnabled();
  await next.click();
  await expect(page.getByRole("navigation", { name: "Pay run steps" })).toContainText(
    "Hours & earnings",
  );
  await expect(page).toHaveURL(/step=2/);
});
