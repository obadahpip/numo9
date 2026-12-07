import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";
import { mockCsrf } from "./helpers";

/** Q-01-T18 — Demo page → instant demo organisation (U-07) with a progress state, timed. */
const ORG = "0b9a1f3e-1111-4c2d-9e8f-123456789abc";

test("demo created and opened in under 10 s, progress shown meanwhile", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/api/v1/demo", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 2500)); // creation takes a moment
    await route.fulfill({
      status: 201,
      json: { organisation: ORG, name: "Maple & Pine (demo)", anonymous: true },
    });
  });
  await page.route(`**/o/${ORG}/home`, (route) =>
    route.fulfill({ contentType: "text/html", body: "<h1>Demo home</h1>" }),
  );
  await page.goto("/en/demo");
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
  const started = Date.now();
  await page.getByRole("button", { name: "Open the demo" }).click();
  await expect(page.getByTestId("demo-progress")).toContainText("Setting up your demo…");
  await page.waitForURL(`**/o/${ORG}/home`);
  const seconds = (Date.now() - started) / 1000;
  test.info().annotations.push({ type: "demo ready", description: `${seconds.toFixed(1)} s` });
  expect(seconds).toBeLessThan(10);
});

test("rate limit: the visitor is told what to do", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/api/v1/demo", (route) =>
    route.fulfill({ status: 429, json: { code: "demo.too_many", detail: "Too many demos." } }),
  );
  await page.goto("/en/demo");
  await page.getByRole("button", { name: "Open the demo" }).click();
  await expect(page.getByTestId("demo-hero").getByRole("alert")).toContainText("Too many demos");
});
