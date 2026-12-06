import { defineConfig } from "@playwright/test";

/**
 * Playwright for the public website (Q-01): its pages fetch the public catalogue on the server
 * (Q-01-T06/T07), which a browser route can't intercept, so the suite runs against two
 * `next start` servers of the same build:
 *
 * - `live` (port 3101) — NUMO9_PUBLIC_API_URL points at `e2e/web/mock-public-api.mjs` (port 3199),
 *   which serves the sample catalogue in `e2e/web/fixtures/catalogue.json`;
 * - `down` (port 3102) — NUMO9_PUBLIC_API_URL points at a closed port: the API is unreachable and
 *   the pages render the build-time snapshot with "Prices as of".
 *
 * Browser-side calls (sign-up, demo, founding refresh) are answered with `page.route` in the specs.
 *
 *   pnpm --filter @numo9/frontend run build
 *   pnpm --filter @numo9/frontend exec playwright test -c playwright.web.config.ts
 */
const LIVE = 3101;
const DOWN = 3102;
const API = 3199;

const server = (port: number, api: string) => ({
  command: `pnpm exec next start --hostname 127.0.0.1 --port ${port}`,
  url: `http://127.0.0.1:${port}/en`,
  reuseExistingServer: !process.env.CI,
  timeout: 120_000,
  env: {
    NUMO9_PUBLIC_API_URL: api,
    NUMO9_PSEUDO_LOCALE: "1",
    NUMO9_STATUS_URL: "https://status.numo9.example",
  },
});

export default defineConfig({
  testDir: "e2e/web",
  timeout: 30_000,
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  use: {
    browserName: "chromium",
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE }
      : {},
  },
  projects: [
    {
      name: "live",
      testIgnore: /fallback\.spec\.ts/,
      use: { baseURL: `http://127.0.0.1:${LIVE}` },
    },
    {
      name: "down",
      testMatch: /fallback\.spec\.ts/,
      use: { baseURL: `http://127.0.0.1:${DOWN}` },
    },
  ],
  webServer: [
    {
      command: `node e2e/web/mock-public-api.mjs ${API}`,
      url: `http://127.0.0.1:${API}/healthz`,
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
    },
    server(LIVE, `http://127.0.0.1:${API}`),
    server(DOWN, "http://127.0.0.1:9"),
  ],
});
