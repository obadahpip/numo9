import { expect, test, type Page } from "@playwright/test";

import { period, schedule } from "../src/payroll/schedules/fixtures";
import {
  BIRCH,
  BIRCH_SCHEDULE,
  HARBOUR,
  HARBOUR_RUN,
  overview,
  PRACTICE,
} from "../src/practicepayroll/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * N-10-T06 — practice payroll overview + launch the organisation's wizard. Acceptance: opens the
 * correct organisation context. On a mocked API: the practice "Payroll" page lists the assigned
 * organisations most urgent first (status chips in words, remittance due, the action of each
 * row; axe clean); "Run payroll" on Birch Holdings opens /o/<Birch>/payroll/runs/new with Birch's
 * semi-monthly schedule and the Dec 1–15 period pre-selected — the shell's organisation switcher
 * names Birch "via Northfield CPA LLP", the wizard asks Birch's API only, and no banner is shown;
 * "Continue run" on Harbour opens Harbour's run.
 */
const FIRM = "Northfield CPA LLP";

async function mockPractice(page: Page) {
  await mockCsrf(page);
  await page.route("**/api/v1/practice/payroll/overview?*", (route) =>
    route.fulfill({ json: overview() }),
  );
  await page.route("**/api/v1/me/organisations", (route) =>
    route.fulfill({
      json: [
        { id: BIRCH, name: "Birch Holdings Inc." },
        { id: HARBOUR, name: "Harbour Café Ltd." },
      ].map((org) => ({
        ...org,
        status: "active",
        time_zone: "America/Toronto",
        membership: null,
        via_practices: [
          {
            practice_id: PRACTICE,
            practice_name: FIRM,
            practice_role: "payroll_specialist",
            assignment_role: "payroll",
            assigned_staff: true,
          },
        ],
      })),
    }),
  );
}

test("the overview lists the organisations; Run payroll opens Birch's wizard in Birch", async ({
  page,
}) => {
  await mockPractice(page);
  const orgRequests: string[] = [];
  page.on("request", (request) => {
    const match = /\/api\/v1\/o\/([^/]+)\//.exec(request.url());
    if (match?.[1]) orgRequests.push(match[1]);
  });
  // Birch has two schedules: without the pre-selection the first (weekly) would be chosen.
  await page.route(`**/api/v1/o/${BIRCH}/payroll/schedules`, (route) =>
    route.fulfill({
      json: {
        results: [
          schedule({ id: "11111111-2222-4333-8444-555555555555", name: "Weekly hourly" }),
          schedule({
            id: BIRCH_SCHEDULE,
            name: "Semi-monthly",
            frequency: "semi_monthly",
            frequency_label: "Semi-monthly",
            periods_per_year: 24,
          }),
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${BIRCH}/payroll/schedules/*/periods*`, (route) =>
    route.fulfill({
      json: {
        results: [
          period({ start: "2026-11-16", end: "2026-11-30", pay_date: "2026-11-30" }),
          period({ start: "2026-12-01", end: "2026-12-15", pay_date: "2026-12-15" }),
          period({ start: "2026-12-16", end: "2026-12-31", pay_date: "2026-12-31" }),
        ],
      },
    }),
  );

  await page.goto(`/p/${PRACTICE}/payroll`);
  await expect(page.getByRole("heading", { level: 1, name: "Payroll" })).toBeVisible();
  await expect(
    page.getByRole("navigation").getByRole("link", { name: "Payroll" }).first(),
  ).toHaveAttribute("aria-current", "page");
  const table = page.getByRole("table", { name: "Organisations and their next pay" });
  await expect(table.getByRole("rowheader")).toHaveText([
    "Harbour Café Ltd.",
    "Maple & Pine Supply Co.",
    /^Birch Holdings Inc\./,
    "Cedar Ridge Landscaping",
  ]);
  await expect(table.getByRole("row").nth(1)).toContainText("2 days late");
  await expect(table.getByRole("row").nth(1)).toContainText("Overdue");
  await expect(table.getByRole("row").nth(2)).toContainText("Awaiting approval");
  await expectAccessible(page);

  await page.getByRole("link", { name: "Run payroll: Birch Holdings Inc." }).click();
  await page.waitForURL(`**/o/${BIRCH}/payroll/runs/new?*`);
  const url = new URL(page.url());
  expect(url.searchParams.get("schedule")).toBe(BIRCH_SCHEDULE);
  expect(url.searchParams.get("period_start")).toBe("2026-12-01");
  await expect(page.getByRole("heading", { name: "New pay run" })).toBeVisible();
  await expect(page.getByLabel("Pay schedule")).toHaveValue(BIRCH_SCHEDULE);
  await expect(page.getByLabel("Pay period")).toHaveValue("2026-12-01");
  // The organisation context: the shell names Birch (through the practice) — no banner.
  await expect(
    page.getByRole("banner").getByRole("button", { name: /Switch organisation/ }),
  ).toHaveAccessibleName(`Switch organisation Birch Holdings Inc. via ${FIRM}`);
  await expect(page.locator("[data-org-context-banner]")).toHaveCount(0);
  expect(new Set(orgRequests)).toEqual(new Set([BIRCH]));
});

test("Continue run opens the organisation's run", async ({ page }) => {
  await mockPractice(page);
  await page.route(`**/api/v1/o/${HARBOUR}/**`, (route) =>
    route.fulfill({ status: 404, json: { detail: "Not found." } }),
  );
  await page.goto(`/p/${PRACTICE}/payroll?filter=overdue`);
  await expect(page.getByRole("button", { name: "Overdue 1" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.getByRole("link", { name: "Continue run 2026-49: Harbour Café Ltd." }).click();
  await page.waitForURL(`**/o/${HARBOUR}/payroll/runs/${HARBOUR_RUN}`);
  await expect(
    page.getByRole("banner").getByRole("button", { name: /Switch organisation/ }),
  ).toHaveAccessibleName(`Switch organisation Harbour Café Ltd. via ${FIRM}`);
});
