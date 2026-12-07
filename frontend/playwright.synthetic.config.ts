import { defineConfig } from "@playwright/test";

/**
 * Synthetic golden-path monitor (S-04-T11): runs `synthetic/*.spec.ts` against a deployed
 * environment (no local server). Started every 5 minutes by
 * `infra/monitoring/synthetic/run-golden-path.sh`, which turns the result into Prometheus
 * metrics (alert NUMO9SyntheticGoldenPathFailing).
 *
 *   SYNTHETIC_BASE_URL=https://app.<domain> SYNTHETIC_EMAIL=… SYNTHETIC_PASSWORD=… \
 *   SYNTHETIC_ORG=<organisation public id> \
 *     pnpm --filter @numo9/frontend exec playwright test -c playwright.synthetic.config.ts
 */
export default defineConfig({
  testDir: "synthetic",
  timeout: 60_000,
  retries: 1, // one retry: a single network blip is not an outage
  workers: 1,
  forbidOnly: true,
  reporter: [
    ["list"],
    ["json", { outputFile: process.env.SYNTHETIC_REPORT ?? "synthetic-report.json" }],
  ],
  use: {
    baseURL: process.env.SYNTHETIC_BASE_URL,
    browserName: "chromium",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
