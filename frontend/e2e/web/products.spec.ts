import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

import { blockOf, seedPage } from "./fixtures/cms-seed";

/**
 * Q-01-T10 — the five product pages render from the CMS: the mock public API serves the backend's
 * real initial page set (products-<code>), and each page shows that page's blocks in order with
 * its links in the website's language tree.
 */
const PRODUCTS = ["accounting", "tax", "payroll", "inventory", "finance"] as const;

for (const code of PRODUCTS) {
  test(`product page ${code} renders from its CMS page`, async ({ page }) => {
    const cms = seedPage(`products-${code}`);
    const hero = blockOf(cms, "hero") as { heading: string; subheading: string };
    const highlight = blockOf(cms, "product_highlight") as { heading: string; bullets: string[] };
    const response = await page.goto(`/en/products/${code}`);
    expect(response?.status()).toBe(200);
    const main = page.locator("main#main");
    await expect(main).toHaveAttribute("data-source", "cms");
    await expect(main.locator(`[data-cms-page="products-${code}"]`)).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(hero.heading);
    await expect(main.getByText(hero.subheading)).toBeVisible();
    await expect(main.getByRole("heading", { level: 2, name: highlight.heading })).toBeVisible();
    for (const bullet of highlight.bullets) {
      await expect(main.getByRole("listitem").filter({ hasText: bullet }).first()).toBeVisible();
    }
    // blocks in the editor's order
    const types = await main
      .locator("[data-block-type]")
      .evaluateAll((els) => els.map((e) => e.getAttribute("data-block-type")));
    expect(types).toEqual(cms.blocks.map((b) => b.type));
    // CMS links (/signup, /pricing, /demo) → the website's language tree
    const heroLinks = main.locator('[data-block-type="hero"] a');
    await expect(heroLinks.first()).toHaveAttribute("href", "/en/start/trial");
    await expect(heroLinks.nth(1)).toHaveAttribute("href", "/en/pricing");
    await expect(main.locator('[data-block-type="cta"] a').nth(1)).toHaveAttribute(
      "href",
      "/en/demo",
    );
    // the other four products close the page
    await expect(page.getByTestId("product-others").getByRole("link")).toHaveCount(4);
    await expect(page).toHaveTitle(`${cms.title} · Numo9`);
    const findings = blocking(await runAxe(page));
    expect(findings, describeFindings(findings)).toEqual([]);
  });
}

test("mega-nav → product page; products overview lists the five", async ({ page }) => {
  await page.goto("/en/products");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Five products. One set of books.",
  );
  const tiles = page.getByTestId("products-overview").getByRole("link");
  await expect(tiles).toHaveCount(5);
  await tiles.filter({ hasText: "Payroll" }).click();
  await expect(page).toHaveURL(/\/en\/products\/payroll$/);
  await expect(page.locator("main#main")).toHaveAttribute("data-source", "cms");
});

test("French product page renders its own French CMS copy (X-03-T06), never English blocks", async ({
  page,
}) => {
  await page.goto("/fr/produits/taxes");
  const main = page.locator("main#main");
  await expect(main).toHaveAttribute("data-source", "cms");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "La TPS/TVH et la TVQ, directement de vos livres",
  );
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  await expect(page.getByTestId("product-hero").getByRole("link").first()).toHaveAttribute(
    "href",
    "/fr/commencer/essai",
  );
});

test("an unknown product is the website 404", async ({ page }) => {
  const response = await page.goto("/en/products/spaceships");
  expect(response?.status()).toBe(404);
});
