import { expect, test } from "@playwright/test";

/**
 * X-03-T02 — French website addresses use French slugs: `/fr/tarifs` answers the pricing page in
 * French; the English spelling `/fr/pricing` is a permanent redirect to it; French links stay in
 * the French slugs.
 */
test("/fr/tarifs resolves in French", async ({ page }) => {
  const response = await page.goto("/fr/tarifs");
  expect(response?.status()).toBe(200);
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  expect(new URL(page.url()).pathname).toBe("/fr/tarifs");
});

test("/fr/pricing → 301 /fr/tarifs", async ({ request }) => {
  const response = await request.get("/fr/pricing", { maxRedirects: 0 });
  expect(response.status()).toBe(301);
  expect(new URL(response.headers()["location"]!, "http://x").pathname).toBe("/fr/tarifs");
});

test("French pages link to French slugs", async ({ page }) => {
  await page.goto("/fr/produits/paie");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  const hrefs = await page
    .locator('a[href^="/fr/"]')
    .evaluateAll((links) => links.map((a) => a.getAttribute("href")));
  for (const href of hrefs) {
    expect(href).not.toMatch(/^\/fr\/(pricing|products|accountants|resources|legal|start|about)\b/);
  }
});
