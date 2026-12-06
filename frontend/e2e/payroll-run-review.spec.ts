import { expect, test } from "@playwright/test";

import { explanationAtMaximum } from "../src/payroll/runs/explainFixtures";
import { RUN_ID, submittedRun } from "../src/payroll/runs/fixtures";
import { calculatedRun, reviewGrid } from "../src/payroll/runs/reviewFixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-04-T26 — pay-run wizard step 3 on a mocked API: the per-employee breakdown, the "CPP max
 * reached" badge with its sentence, an ⓘ and the `E` shortcut opening "Explain this deduction";
 * axe clean. N-02-T17 — the variance panel flags (±15 %, new, terminated) and Submit for approval
 * moves the run to step 4.
 */
const ORG = "org-1";
const RUN = `**/api/v1/o/${ORG}/payroll/runs/${RUN_ID}`;

test("step 3: breakdown with the CPP max badge; ⓘ and E explain", async ({ page }) => {
  await mockCsrf(page);
  // Later routes take precedence: the explain route is registered after the lines one.
  await page.route(`${RUN}/lines**`, (route) => route.fulfill({ json: reviewGrid() }));
  await page.route(`${RUN}/lines/*/explain`, (route) =>
    route.fulfill({ json: explanationAtMaximum() }),
  );
  await page.route(RUN, (route) => route.fulfill({ json: calculatedRun() }));

  await page.goto(`/o/${ORG}/payroll/runs/${RUN_ID}`);
  const table = page.getByRole("table", { name: /Breakdown of 3 employees/ });
  const maya = table.getByRole("row", { name: /Maya Chen/ });
  await expect(maya.getByText("CPP max reached")).toBeVisible();
  await expect(
    page.getByText(
      "Maya Chen reached the 2026 CPP maximum (4,230.45) on this run. No CPP is deducted for the rest of 2026.",
    ),
  ).toBeVisible();
  await expectAccessible(page);

  await maya.getByRole("button", { name: "Explain CPP / QPP for Maya Chen" }).click();
  const drawer = page.getByRole("dialog", { name: /Explain this deduction — Maya Chen/ });
  await expect(drawer.getByText("T4127 July 2026")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toHaveCount(0);

  await maya.focus();
  await page.keyboard.press("e");
  await expect(
    page.getByRole("dialog", {
      name: "Explain this deduction — Maya Chen · All source deductions",
    }),
  ).toBeVisible();
});

test("step 3: variance flags shown; submit for approval opens step 4", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`${RUN}/lines**`, (route) => route.fulfill({ json: reviewGrid() }));
  await page.route(`${RUN}/submit`, (route) => route.fulfill({ json: submittedRun() }));
  await page.route(RUN, (route) => route.fulfill({ json: calculatedRun() }));

  await page.goto(`/o/${ORG}/payroll/runs/${RUN_ID}`);
  const panel = page.getByRole("region", { name: "Variance vs last run (2026-24)" });
  const flagged = panel.getByRole("list", { name: "3 employees flagged" });
  await expect(flagged.getByRole("listitem").nth(0)).toContainText("Omar Haddad");
  await expect(flagged.getByRole("listitem").nth(0)).toContainText("+21.4 %");
  await expect(flagged.getByRole("listitem").nth(1)).toContainText("New");
  await expect(flagged.getByRole("listitem").nth(2)).toContainText("Terminated");
  await expectAccessible(page);

  await page.getByRole("button", { name: "Submit for approval ›" }).click();
  await expect(page.locator("[aria-current=step]")).toContainText("Approve");
});
