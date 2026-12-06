import { expect, test, type Page } from "@playwright/test";

import { earlierStub, latestStub, me, ORG, stubDetail } from "../src/selfservice/fixtures";
import { expectAccessible, expectNoHorizontalScroll } from "./auth-helpers";
import { mockEntitlements } from "./entitlements-fixtures";
import { WITH_LEAVE } from "./leave-helpers";

/**
 * M-06-T07 acceptance (mocked self-service API, shapes of backend/numo9/people/me_api.py — the
 * figures-equal-the-register check runs against the real API in
 * backend/tests/test_people_me_api.py): from the home "Latest pay" card the employee opens the
 * stub; the stub's totals are the register line's (gross, deductions, net — the list row's
 * figures), Download PDF follows the signed link; on a 375 px phone the viewer replaces the list
 * with a way back; axe clean.
 */
const PDF = "https://files.example.test/stub.pdf";

async function mockPay(page: Page): Promise<string[]> {
  const pdfCalls: string[] = [];
  await mockEntitlements(page, ORG, WITH_LEAVE);
  await page.route(`**/api/v1/o/${ORG}/me`, (route) => route.fulfill({ json: me() }));
  await page.route(`**/api/v1/o/${ORG}/me/pay-stubs**`, (route) => {
    const url = route.request().url();
    if (url.includes("/pdf")) {
      pdfCalls.push(url);
      return route.fulfill({
        json: { url: PDF, expires_at: "2026-12-06T10:05:00Z", name: "stub.pdf", version: 1 },
      });
    }
    if (url.includes(`/pay-stubs/${latestStub.id}`)) return route.fulfill({ json: stubDetail() });
    return route.fulfill({ json: { years: [2026], results: [latestStub, earlierStub] } });
  });
  await page.route(PDF, (route) =>
    // (served as a page here: a real PDF would start a download in the headless browser)
    route.fulfill({ body: "<p>stub.pdf</p>", headers: { "Content-Type": "text/html" } }),
  );
  return pdfCalls;
}

test("home Latest pay → stub with the register's figures → PDF (desktop)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const pdfCalls = await mockPay(page);
  await page.goto(`/o/${ORG}/me`);
  await page.locator("[data-card='latest-pay']").click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/me/pay\\?stub=${latestStub.id}`));
  const view = page.locator("[data-stub-view]");
  await expect(view.locator("[data-stub-net]")).toHaveText("$1,698.42");
  // register line figures (the list row = the posted line = the register)
  await expect(view.locator("[data-total='Gross pay']")).toHaveText("$2,307.69");
  await expect(view.locator("[data-total='Total deductions']")).toHaveText("$609.27");
  await expect(view.locator("[data-total='Net pay']")).toHaveText("$1,698.42");
  await expect(page.locator(`[data-stub-row='${latestStub.id}']`)).toContainText("$1,698.42");
  await expectAccessible(page);
  await view.getByRole("button", { name: "Download PDF" }).click();
  await expect.poll(() => pdfCalls.length).toBe(1);
  expect(pdfCalls[0]).toContain("download=1");
});

test("stubs on a 375 px phone: list, viewer, back", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await mockPay(page);
  await page.goto(`/o/${ORG}/me/pay`);
  const rows = page.locator("[data-stub-list] button");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(1)).toContainText("Corrected");
  await expectNoHorizontalScroll(page);
  await rows.first().click();
  await expect(page.locator("[data-stub-view]")).toBeVisible();
  await expect(page.locator("[data-stub-list]")).toBeHidden();
  await expectAccessible(page);
  await page.getByRole("button", { name: "All pay stubs" }).click();
  await expect(page.locator("[data-stub-list]")).toBeVisible();
});
