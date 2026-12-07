import { readFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

/** Q-01-T11 — Packages & Pricing: toggle, cards, matrix = in-app matrix (fixture from the API). */
const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/catalogue.json", import.meta.url), "utf8"),
) as {
  en: {
    feature_matrix: {
      packages: { code: string }[];
      features: { key: string; packages: string[] }[];
    };
  };
};

test.describe("desktop", () => {
  test.use({ viewport: { width: 1280, height: 900 } });

  test("monthly / yearly toggle, cards, GST/HST note, FAQ", async ({ page }) => {
    await page.goto("/en/pricing");
    const growth = page.locator('[data-package="growth"]');
    await expect(growth.getByTestId("package-price")).toHaveText("$59.00");
    await page.getByText("Yearly", { exact: true }).click();
    await expect(growth.getByTestId("package-price")).toHaveText("$590.00");
    await expect(growth.getByText("Save 16% with yearly billing")).toBeVisible();
    await expect(
      growth.getByRole("link", { name: "Subscribe now to Growth (sample)" }),
    ).toHaveAttribute("href", "/en/start/trial?package=growth&interval=year&intent=subscribe");
    await expect(
      page.getByText("Prices in Canadian dollars, before GST/HST.").first(),
    ).toBeVisible();
    await page.getByText("Are prices before GST/HST?").click();
    await expect(page.getByText(/The tax for your province is added/)).toBeVisible();
    const findings = blocking(await runAxe(page));
    expect(findings, describeFindings(findings)).toEqual([]);
  });

  test("gap-61: the matrix shows exactly the in-app matrix, groups expand, header stays visible", async ({
    page,
  }) => {
    await page.goto("/en/pricing");
    const matrix = page.getByTestId("feature-matrix");
    await page.getByRole("button", { name: "Open all" }).click();
    const rows = matrix.locator("tr[data-feature]");
    await expect(rows).toHaveCount(fixture.en.feature_matrix.features.length);
    const codes = fixture.en.feature_matrix.packages.map((p) => p.code);
    for (const row of fixture.en.feature_matrix.features.slice(0, 40)) {
      const marks = await matrix
        .locator(`tr[data-feature="${row.key}"] td`)
        .evaluateAll((cells) => cells.map((c) => (c as HTMLElement).dataset.included));
      expect(marks).toEqual(codes.map((code) => (row.packages.includes(code) ? "yes" : "no")));
    }
    await page.getByRole("button", { name: "Close all" }).click();
    const payroll = page.getByRole("button", { name: /^Payroll/ });
    await payroll.click();
    await expect(payroll).toHaveAttribute("aria-expanded", "true");
    await matrix
      .locator('tbody[data-group="payroll"] tr[data-feature]')
      .last()
      .scrollIntoViewIfNeeded();
    const header = await matrix.locator("thead th").first().boundingBox();
    expect(header?.y ?? 99).toBeLessThan(5); // sticky header at the top of the viewport
  });

  test("@visual package cards (desktop)", async ({ page }) => {
    await page.goto("/en/pricing");
    await expect(page.getByTestId("package-card").first()).toBeVisible();
    await expect(page.locator("ul:has(> [data-testid=package-card])")).toHaveScreenshot(
      "pricing-cards-1280.png",
    );
  });
});

test.describe("phone", () => {
  test.use({ viewport: { width: 360, height: 800 } });

  test("stacked cards with a sticky package selector", async ({ page }) => {
    await page.goto("/en/pricing");
    const cards = page.getByTestId("package-card");
    const boxes = await cards.evaluateAll((els) => els.map((el) => el.getBoundingClientRect().x));
    expect(new Set(boxes.map(Math.round)).size).toBe(1); // one column
    const selector = page.getByRole("navigation", { name: "Packages" });
    await selector.getByRole("link", { name: "Complete (sample)" }).click();
    await expect(page.locator("#package-complete")).toBeInViewport();
    const box = await selector.boundingBox();
    expect(box?.y ?? 99).toBeLessThan(5); // stuck to the top
    const findings = blocking(await runAxe(page));
    expect(findings, describeFindings(findings)).toEqual([]);
  });

  test("@visual package cards (phone)", async ({ page }) => {
    await page.goto("/en/pricing");
    await expect(page.locator("#package-growth")).toHaveScreenshot("pricing-card-360.png");
  });
});
