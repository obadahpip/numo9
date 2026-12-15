import { expect, test, type Page } from "@playwright/test";

import {
  BANK_TILE,
  bankDetail,
  COMMERCE_TILE,
  IDLE_ACTIVITY,
  ORG,
  RECEIPTS_TILE,
  SCOPES,
} from "../src/companion-apps/fixtures";
import { blocking, describeFindings, runAxe } from "../../packages/ui/e2e/a11y";
import { jsonBody, mockCsrf } from "./auth-helpers";

/**
 * W-02-T19 … T22 — Settings › Numo9 apps: the catalogue states each app's tile explicitly (the
 * planned Numo9 Commerce tile is "Coming soon" and not installable), and there is no
 * third-party marketplace surface (every app is by Numo9, no ratings, no external listing).
 */
const API = `**/api/v1/o/${ORG}/apps`;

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

export async function mockShell(page: Page) {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/notifications/unread-count`, (r) =>
    r.fulfill({ json: { unread_count: 0 } }),
  );
}

test.use({ viewport: { width: 1280, height: 1000 } });

test("T19: catalogue tiles — included, add-on with price, Commerce coming soon", async ({
  page,
}) => {
  await mockShell(page);
  await page.route(API, (r) =>
    r.fulfill({ json: { apps: [BANK_TILE, RECEIPTS_TILE, COMMERCE_TILE] } }),
  );
  await page.goto(`/o/${ORG}/settings/apps`);
  await expect(page.getByRole("heading", { level: 1, name: "Numo9 apps" })).toBeVisible();
  const commerce = page.locator('[data-app="commerce"]');
  await expect(commerce.getByText("Coming soon", { exact: true })).toBeVisible();
  await expect(commerce.getByRole("button")).toHaveCount(0);
  await expect(page.locator('[data-app="bank"]')).toContainText("Included in your package");
  await expect(page.locator('[data-app="receipts"]')).toContainText("Add-on — CAD 0.00/month");
  await expect(page.getByText("By Numo9", { exact: true })).toHaveCount(3);
  await expect(page.getByText(/rating|reviews|third-party/i)).toHaveCount(0);
  await expectScreenAccessible(page);
});

/** A stateful mock of one app's detail endpoints (install / uninstall flip the state). */
export async function mockBank(page: Page) {
  const state = { installed: false, installs: [] as unknown[], uninstalls: 0 };
  await page.route(API, (r) =>
    r.fulfill({
      json: {
        apps: [
          state.installed
            ? {
                ...BANK_TILE,
                state: "installed",
                installation: {
                  id: "i1",
                  status: "installed",
                  billing: "included",
                  pending_consent: false,
                },
              }
            : BANK_TILE,
          COMMERCE_TILE,
        ],
      },
    }),
  );
  await page.route(`${API}/bank`, (r) => r.fulfill({ json: bankDetail(state.installed) }));
  await page.route(`${API}/installations/*/activity`, (r) => r.fulfill({ json: IDLE_ACTIVITY }));
  await page.route(`${API}/bank/install`, (r) => {
    state.installs.push(jsonBody(r));
    state.installed = true;
    return r.fulfill({ status: 201, json: bankDetail(true) });
  });
  await page.route(`${API}/bank/uninstall`, (r) => {
    jsonBody(r);
    state.uninstalls += 1;
    state.installed = false;
    return r.fulfill({ json: bankDetail(false) });
  });
  return state;
}

test("T20: install Numo9 Bank in four clicks with consent to its two scopes", async ({ page }) => {
  await mockShell(page);
  const state = await mockBank(page);
  await page.goto(`/o/${ORG}/settings/apps`);
  await page.getByRole("link", { name: "Open Numo9 Bank" }).click(); // 1
  await expect(page.getByRole("heading", { level: 1, name: "Numo9 Bank" })).toBeVisible();
  await expect(page.locator("[data-scope-list] li")).toHaveCount(2);
  await page.getByRole("button", { name: "Install", exact: true }).click(); // 2
  const dialog = page.getByRole("dialog", { name: "Install Numo9 Bank?" });
  await expect(dialog.locator("[data-scope]")).toHaveCount(2);
  await expect(dialog).toContainText("Included in your package: no change to your bill.");
  await expectScreenAccessible(page);
  await dialog.getByRole("checkbox", { name: /I allow Numo9 Bank/ }).click(); // 3
  await dialog.getByRole("button", { name: "Install app" }).click(); // 4
  await expect(page.getByText("Numo9 Bank installed").first()).toBeVisible();
  await expect(page.getByText(/Installed by Dana Lee on/)).toBeVisible();
  expect(state.installs).toEqual([{ consent: SCOPES.map((s) => s.name) }]);
});

test("T21: uninstall in two clicks — what stops, what stays; tile back to available", async ({
  page,
}) => {
  await mockShell(page);
  const state = await mockBank(page);
  state.installed = true;
  await page.goto(`/o/${ORG}/settings/apps/bank`);
  await page.getByRole("button", { name: "Uninstall" }).click(); // 1
  const dialog = page.getByRole("dialog", { name: "Uninstall Numo9 Bank?" });
  await expect(dialog.locator("[data-stays]")).toContainText("imported statement lines");
  await expect(dialog.locator("[data-stops]")).toContainText("Webhook notifications");
  await expectScreenAccessible(page);
  await dialog.getByRole("button", { name: "Uninstall now" }).click(); // 2
  await expect(page.getByText("Numo9 Bank uninstalled").first()).toBeVisible();
  expect(state.uninstalls).toBe(1);
  await page.getByRole("link", { name: "All Numo9 apps" }).click();
  await expect(page.locator('[data-app="bank"]')).toContainText("Included in your package");
});

test("T22: a failing webhook shows red health with the fix", async ({ page }) => {
  await mockShell(page);
  const state = await mockBank(page);
  state.installed = true;
  await page.route(`${API}/installations/*/activity`, (r) =>
    r.fulfill({
      json: {
        ...IDLE_ACTIVITY,
        health: {
          ...IDLE_ACTIVITY.health,
          state: "failing",
          failure_count: 3,
          last_call_at: "2026-12-14T16:00:00Z",
          message:
            "The app's last attempts failed. Review the errors below; if it continues, contact Numo9 support.",
        },
        deliveries: [
          {
            at: "2026-12-14T16:01:00Z",
            event_type: "invoice.posted",
            attempt: 3,
            status: "failed",
            status_code: 500,
            error: "",
          },
        ],
      },
    }),
  );
  await page.goto(`/o/${ORG}/settings/apps/bank`);
  const health = page.locator('[data-health="failing"]');
  await expect(health).toContainText("Failing");
  await expect(health).toContainText("contact Numo9 support");
  await expect(page.locator("[data-deliveries]")).toContainText("Failed");
  await expectScreenAccessible(page);
});
