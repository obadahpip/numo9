import type { Page } from "@playwright/test";

import { ORG, worker, workerPage, workerRow } from "../src/people/fixtures";
import { mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements } from "./entitlements-fixtures";

/** Entitlements with the HR worker master (Payroll product, catalogue 0013). */
export const WITH_HR = entitlements({
  products: ["accounting", "payroll", "practice", "portal"],
  features: [
    ...(entitlements().features as string[]),
    "payroll.hr_core.read",
    "payroll.hr_core.write",
  ],
});

/** `count` list rows E-0001 … with masked SINs only. */
export function manyWorkers(count: number) {
  return Array.from({ length: count }, (_, index) => {
    const n = index + 1;
    return workerRow({
      id: `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
      employee_number: `E-${String(n).padStart(4, "0")}`,
      display_name: `First${n} Last${n}`,
      legal_first_name: `First${n}`,
      legal_last_name: `Last${String(n).padStart(4, "0")}`,
      sin: { masked: `*** *** ${String(n % 1000).padStart(3, "0")}`, has_value: true },
    });
  });
}

/** The workers API (M-01) on fixed answers; returns the URLs requested. */
export async function mockWorkers(
  page: Page,
  rows = [workerRow()],
  answered: number[] = [],
): Promise<string[]> {
  const requests: string[] = [];
  await mockCsrf(page);
  await mockEntitlements(page, ORG, WITH_HR);
  await page.route(`**/api/v1/o/${ORG}/views*`, (route) => route.fulfill({ json: [] }));
  await page.route(`**/api/v1/o/${ORG}/people/workers?*`, (route) => {
    requests.push(route.request().url());
    answered.push(Date.now());
    return route.fulfill({ json: workerPage(rows) });
  });
  await page.route(`**/api/v1/o/${ORG}/people/workers/*`, (route) => {
    const url = route.request().url();
    requests.push(url);
    if (url.endsWith("/reveal-sin")) return route.fulfill({ json: { value: "046454286" } });
    return route.fulfill({ json: worker() });
  });
  return requests;
}
