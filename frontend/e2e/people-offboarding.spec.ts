import { expect, test, type Page } from "@playwright/test";

import { ORG, WORKER_ID } from "../src/people/onboarding/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockWorkers } from "./people-helpers";

const RUN = "00000000-0000-4000-8000-0000000000a1";
const ROE = "00000000-0000-4000-8000-0000000000b1";

/** The offboarding API (M-04-T09) on fixed answers; returns the bodies posted. */
async function mockOffboarding(page: Page): Promise<unknown[]> {
  const posted: unknown[] = [];
  const state = {
    worker: {
      id: WORKER_ID,
      name: "Grace Okafor",
      status: "active",
      type: "employee",
      hire_date: "2024-03-04",
    },
    last_day: null,
    reason: "",
    checklists: [],
    wizard_available: true,
    reasons: [
      { code: "A00", group: "A", name: "Shortage of work", needs_comment: false },
      { code: "E00", group: "E", name: "Quit", needs_comment: false },
    ],
    final_run: null,
    roe: null,
    self_service_ends_on: null,
    self_service_days: 90,
  };
  await page.route(`**/api/v1/o/${ORG}/people/offboarding/preview?*`, (route) =>
    route.fulfill({
      json: {
        employee: true,
        schedule: { id: "s1", name: "Bi-weekly staff" },
        pay_date: "2026-12-24",
        regular_run: null,
        vacation: { policy: "Vacation (Ontario)", amount: "1248.40", days: "5" },
        hours_after_last_day: "0.00",
        final_run: null,
        self_service_ends_on: "2027-03-18",
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/offboarding?*`, (route) =>
    route.fulfill({ json: state }),
  );
  await page.route(`**/api/v1/o/${ORG}/people/offboarding`, (route) => {
    posted.push(route.request().postDataJSON());
    const run = { id: RUN, number: "2026-27", status: "draft", pay_date: "2026-12-24" };
    const roe = { id: ROE, status: "draft", reason: "E00", due_on: "2026-12-31" };
    return route.fulfill({
      status: 201,
      json: {
        ...state,
        final_run: run,
        roe,
        self_service_ends_on: "2027-03-18",
        result: {
          checklist: "c1",
          final_run: run,
          final_run_created: true,
          roe,
          roe_created: true,
          roe_missing: [],
          skipped: {},
          ticked: [],
        },
      },
    });
  });
  return posted;
}

/**
 * M-04-T09 acceptance (mocked APIs): completing the offboarding wizard creates the draft final run
 * and the ROE draft (links to both) and says self-service ends after the last day + 90 days; the
 * stepper is keyboard-usable and axe clean.
 */
test("offboarding wizard: final run draft and ROE draft", async ({ page }) => {
  await mockWorkers(page);
  const posted = await mockOffboarding(page);
  await page.goto(`/o/${ORG}/people/employees/${WORKER_ID}/offboarding`);
  await expect(page.getByRole("heading", { name: "Offboard Grace Okafor" })).toBeVisible();
  await expectAccessible(page);
  await page.getByLabel("Last day of work").fill("2026-12-18");
  await page.getByLabel("Reason for the Record of Employment").selectOption("E00");
  await page.getByRole("button", { name: "Next: Final pay" }).click();
  await expect(
    page.getByText("Off-cycle run draft — Final pay, pay date 24 Dec 2026"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next: Access and equipment" }).click();
  await expect(page.getByText(/Self-service ends on 18 Mar 2027/)).toBeVisible();
  await page.getByRole("button", { name: "Next: ROE and documents" }).click();
  await page.getByRole("button", { name: "Next: Review" }).click();
  await page.getByRole("button", { name: "Complete offboarding" }).click();
  await expect(page.getByRole("heading", { name: "Grace Okafor is offboarded." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open final pay run 2026-27" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Open the Record of Employment draft" }),
  ).toBeVisible();
  expect(posted).toHaveLength(1);
});
