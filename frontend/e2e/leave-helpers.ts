import type { Page } from "@playwright/test";

import { calendar, inbox, ORG, POLICIES, preview } from "../src/leave/fixtures";
import type { CalendarAnswer, InboxAnswer, Preview } from "../src/leave/api";
import { DEPARTMENTS } from "../src/people/fixtures";
import { mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";

/** Entitlements with HR and leave (Payroll product: payroll.hr_core, payroll.hr_leave). */
export const WITH_LEAVE = entitlements({
  products: ["accounting", "payroll", "practice", "portal"],
  features: [
    ...(entitlements().features as string[]),
    "payroll.hr_core.read",
    "payroll.hr_core.write",
    "payroll.hr_leave.read",
    "payroll.hr_leave.write",
  ],
});

/** The leave API (M-03-T10) on fixed answers; returns the URLs requested. */
export async function mockLeave(
  page: Page,
  answers: { calendar?: CalendarAnswer; preview?: Preview; inbox?: InboxAnswer } = {},
): Promise<string[]> {
  const requests: string[] = [];
  await mockCsrf(page);
  await mockEntitlements(page, ORG, WITH_LEAVE);
  await page.clock.setFixedTime(new Date("2026-12-21T15:00:00Z"));
  await page.route(`**/api/v1/o/${ORG}/people/departments*`, (route) =>
    route.fulfill({ json: { results: DEPARTMENTS } }),
  );
  await page.route(`**/api/v1/o/${ORG}/leave/calendar*`, (route) => {
    requests.push(route.request().url());
    return route.fulfill({ json: answers.calendar ?? calendar() });
  });
  await page.route(`**/api/v1/o/${ORG}/leave/policies*`, (route) =>
    route.fulfill({ json: { results: POLICIES } }),
  );
  await page.route(`**/api/v1/o/${ORG}/leave/requests/preview*`, (route) => {
    requests.push(route.request().url());
    return route.fulfill({ json: answers.preview ?? preview() });
  });
  await page.route(`**/api/v1/o/${ORG}/leave/inbox*`, (route) => {
    requests.push(route.request().url());
    return route.fulfill({ json: answers.inbox ?? inbox() });
  });
  return requests;
}
