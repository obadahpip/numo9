import { expect, test, type Page } from "@playwright/test";

import { me, ORG, slipDetail, slipRl1, slipT4, slipT4Earlier } from "../src/selfservice/fixtures";
import { expectAccessible, expectNoHorizontalScroll } from "./auth-helpers";
import { mockEntitlements } from "./entitlements-fixtures";
import { WITH_LEAVE } from "./leave-helpers";

/**
 * M-06-T08 acceptance (mocked self-service API, shapes of backend/numo9/people/me_api.py; the
 * isolation itself — every other employee's issued slip answers 404 — is proven against the real
 * API in backend/tests/test_yearend_issue.py and the /me sweep): the employee sees only their own
 * slips — the list holds what the API returns for them (T4 2026 amended, RL-1, T4 2025), a slip id
 * that isn't theirs shows "isn't in your self-service" and no boxes; the T4 shows its boxes and
 * downloads the copy; the RL-1 has no PDF; home Documents → slips; 375 px; axe clean.
 */
const OTHER = "00000000-0000-4000-8000-0000000009e9";
const PDF = "https://files.example.test/t4.pdf";

async function mockSlips(page: Page): Promise<string[]> {
  const requested: string[] = [];
  await mockEntitlements(page, ORG, WITH_LEAVE);
  await page.route(`**/api/v1/o/${ORG}/me`, (route) => route.fulfill({ json: me() }));
  await page.route(`**/api/v1/o/${ORG}/me/slips**`, (route) => {
    const url = route.request().url();
    requested.push(url);
    if (url.includes("/pdf"))
      return route.fulfill({
        json: { url: PDF, expires_at: "2027-02-21T10:05:00Z", name: "T4-2026-Maya-Chen.pdf" },
      });
    for (const row of [slipT4, slipRl1, slipT4Earlier])
      if (url.endsWith(`/me/slips/${row.id}`)) return route.fulfill({ json: slipDetail(row) });
    if (url.includes("/me/slips/"))
      return route.fulfill({
        status: 404,
        json: { code: "self_service.not_found", detail: "Not found" },
      });
    return route.fulfill({ json: { results: [slipT4, slipRl1, slipT4Earlier] } });
  });
  await page.route(PDF, (route) =>
    route.fulfill({ body: "<p>t4.pdf</p>", headers: { "Content-Type": "text/html" } }),
  );
  return requested;
}

test("home Documents → your slips only → T4 boxes and PDF; RL-1 without PDF", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const requested = await mockSlips(page);
  await page.goto(`/o/${ORG}/me`);
  await page.locator("[data-card='documents']").click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/me/slips$`));
  const rows = page.locator("[data-slip-list] button");
  await expect(rows).toHaveCount(3);
  await expect(page.getByRole("heading", { name: "Tax year 2026" })).toBeVisible();
  await page.locator(`[data-slip-row='${slipT4.id}']`).click();
  const view = page.locator("[data-slip-view]");
  await expect(view.getByRole("heading", { name: "T4 2026" })).toBeVisible();
  await expect(view.locator("[data-box='14']")).toContainText("$68,100.00");
  await expect(view.getByRole("note")).toContainText("replaces the one you received");
  await expectAccessible(page);
  await page.locator(`[data-slip-row='${slipRl1.id}']`).click();
  await expect(view.getByRole("heading", { name: "RL-1 2026" })).toBeVisible();
  await expect(view.getByRole("button", { name: "Download PDF" })).toHaveCount(0);
  await page.locator(`[data-slip-row='${slipT4.id}']`).click();
  await view.getByRole("button", { name: "Download PDF" }).click();
  await expect.poll(() => requested.filter((u) => u.includes("/pdf")).length).toBe(1);
});

test("a slip that isn't yours is not shown (375 px)", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await mockSlips(page);
  await page.goto(`/o/${ORG}/me/slips?slip=${OTHER}`);
  await expect(page.getByText(/isn't in your self-service/)).toBeVisible();
  await expect(page.locator("[data-slip-boxes]")).toHaveCount(0);
  await expectNoHorizontalScroll(page);
  await expectAccessible(page);
});
