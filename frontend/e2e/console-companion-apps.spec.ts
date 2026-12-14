import { expect, test, type Page } from "@playwright/test";

import { REGISTRY_BANK, registryDetail } from "../src/console/companion-apps/fixtures";
import { blocking, describeFindings, runAxe } from "../../packages/ui/e2e/a11y";
import { jsonBody, mockCsrf, mockPlatformMe } from "./auth-helpers";

/**
 * W-02-T23 — Console › Companion apps: the registry list, the manifest editor's lint results,
 * the Platform Owner approves a draft version from the UI, the kill switch.
 */
const API = "**/api/v1/platform/companion-apps";

/**
 * axe on the screen itself (`main` and any open dialog): the shell's language switcher currently
 * fails `label-content-name-mismatch` on every page (shared shell, outside W-02), which
 * `expectAccessible` reports for the whole document.
 */
async function expectScreenAccessible(page: Page): Promise<void> {
  for (const include of ["#main-content", '[role="dialog"]']) {
    if ((await page.locator(include).count()) === 0) continue;
    const findings = blocking(await runAxe(page, { include }));
    expect(findings, describeFindings(findings)).toEqual([]);
  }
}

test.use({ viewport: { width: 1280, height: 1000 } });

test("Platform Owner approves a version from the UI", async ({ page }) => {
  await mockCsrf(page);
  await mockPlatformMe(page, ["platform.console.view", "platform.apps.manage"]);
  let approved = false;
  await page.route(API, (r) => r.fulfill({ json: { apps: [REGISTRY_BANK] } }));
  await page.route(`${API}/lint`, (r) => r.fulfill({ json: { problems: [] } }));
  await page.route(`${API}/bank`, (r) => r.fulfill({ json: registryDetail(!approved) }));
  await page.route(`${API}/bank/installations`, (r) =>
    r.fulfill({ json: { installations: [], active: 0 } }),
  );
  await page.route(`${API}/bank/versions/1.1.0/approve`, (r) => {
    jsonBody(r);
    approved = true;
    return r.fulfill({ json: registryDetail(false) });
  });

  await page.goto("/console/companion-apps");
  await expect(page.getByRole("heading", { level: 1, name: "Companion apps" })).toBeVisible();
  await expect(page.locator('[data-registry-row="bank"]')).toContainText("Available");
  await expect(page.getByText("The manifest passes every check.")).toBeVisible();
  await expectScreenAccessible(page);
  await page.getByRole("link", { name: "Open Numo9 Bank" }).click();
  const draft = page.locator('[data-version="1.1.0"]');
  await expect(draft).toContainText("Draft");
  await draft.getByRole("button", { name: "Approve version" }).click();
  await expect(draft).toContainText("Approved by Priya Shah");
  expect(approved).toBe(true);
  await expectScreenAccessible(page);
});
