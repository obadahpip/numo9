import { expect, test, type Page } from "@playwright/test";

import type { Assessment } from "../src/people/classification/api";
import { workerRow } from "../src/people/fixtures";
import {
  ASSESSMENT,
  assessment,
  badge,
  badges,
  completed,
  history,
  ORG,
  RAVI,
} from "../src/people/classification/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";
import { mockWorkers } from "./people-helpers";

/** Entitlements with HR and worker classification (Payroll product). */
const WITH_CLASSIFICATION = entitlements({
  products: ["accounting", "payroll", "practice", "portal"],
  features: [
    ...(entitlements().features as string[]),
    "payroll.hr_core.read",
    "payroll.classification.read",
    "payroll.classification.write",
  ],
});

/** The classification API on a draft that becomes complete once every answer is saved. */
async function mockClassification(page: Page) {
  await mockCsrf(page);
  await mockEntitlements(page, ORG, WITH_CLASSIFICATION);
  let current: Assessment = assessment();
  await page.route(`**/api/v1/o/${ORG}/people/classifications/history*`, (route) =>
    route.fulfill({ json: history({ draft: current }) }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/classifications/${ASSESSMENT}**`, (route) => {
    if (route.request().method() === "PUT") {
      const code = route.request().url().split("/answers/")[1] ?? "";
      const answers = {
        ...current.answers,
        [code]: { id: code, answer: "yes" as const, note: "", evidence: 0 },
      };
      current = Object.keys(answers).length === 3 ? completed() : { ...current, answers };
    }
    return route.fulfill({ json: current });
  });
}

/**
 * N-11-T09 acceptance (mocked API): the questionnaire is answered with the keyboard alone —
 * Tab to a question, 1 answers Yes, Enter moves to the next factor — until the suggestion
 * appears; disclaimer visible throughout; axe clean. (The plan's "< 4 min" usability target is
 * measured with real users; this walk-through is its scripted path.)
 */
test("classification questionnaire: answer every factor with the keyboard", async ({ page }) => {
  await mockClassification(page);
  await page.goto(`/o/${ORG}/people/employees/${RAVI}/classification`);
  await expect(page.getByRole("note", { name: "Not legal or tax advice" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Factor 1 of 2: Intention" })).toBeVisible();
  await expectAccessible(page);
  for (const name of [
    "Is there a written agreement that says the worker is self-employed?",
    "Does the worker run a business?",
  ]) {
    await page.getByRole("group", { name }).getByRole("radio").first().focus();
    await page.keyboard.press("1");
    await expect(page.getByRole("status")).toHaveText("Draft saved.");
  }
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Factor 2 of 2: Control" })).toBeFocused();
  await page.getByRole("radio").first().focus();
  await page.keyboard.press("1");
  await expect(page.getByText("✓ Contractor-leaning")).toBeVisible();
  await expect(page.getByRole("button", { name: "Review and decide" })).toBeVisible();
});

/**
 * N-11-T10 acceptance (mocked APIs): the classification badge is visible on the worker list —
 * icon + word with its row action — and the Classification filter keeps the matching rows.
 */
test("worker list: classification badge and filter", async ({ page }) => {
  await mockWorkers(page, [
    workerRow(),
    workerRow({
      id: RAVI,
      employee_number: "E-0004",
      display_name: "Ravi Singh",
      legal_first_name: "Ravi",
      legal_last_name: "Singh",
      type: "contractor",
    }),
  ]);
  await page.route(`**/api/v1/o/${ORG}/people/classifications/badges*`, (route) =>
    route.fulfill({ json: badges([badge()]) }),
  );
  await page.goto(`/o/${ORG}/people/employees`);
  await expect(page.getByText("✓ Contractor · confirmed 1 Jul 2026")).toBeVisible();
  await expect(page.getByRole("link", { name: "View Ravi Singh's classification" })).toBeVisible();
  await page.getByLabel("Classification").selectOption("contractor");
  await expect(page.getByRole("link", { name: "Chen, Maya" })).toHaveCount(0);
  await expectAccessible(page);
});
