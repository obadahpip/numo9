import { defineConfig } from "@playwright/test";

/**
 * Production smoke suite (T-05-T19): runs against a deployed Numo9 (production after each
 * deploy, or staging), never against a local build — there is no `webServer`. Read-only checks
 * plus sandbox actions on the dedicated smoke organisation only (`manage.py seed_smoke_org`).
 *
 *   SMOKE_BASE_URL=https://app.<domain> SMOKE_EMAIL=… SMOKE_PASSWORD=… SMOKE_ORG=<uuid> \
 *     [SMOKE_API_KEY=n9_test_…] [SMOKE_WEBSITE_URL=https://<domain>] \
 *     pnpm --filter @numo9/frontend run test:smoke
 *
 * Without SMOKE_BASE_URL every test is skipped (so CI can type-check and list it safely).
 */
export default defineConfig({
  testDir: "smoke",
  timeout: 45_000,
  retries: 1,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  use: {
    baseURL: process.env.SMOKE_BASE_URL,
    browserName: "chromium",
    trace: "retain-on-failure",
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE }
      : {},
  },
});
