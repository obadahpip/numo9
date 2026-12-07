import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

/**
 * Q-01-T20 — no dead ends: unknown website paths get the website 404 (header, footer, search,
 * six key links); every internal link of every built page answers a page (200) or that 404.
 */
const PAGES = [
  "/en",
  "/fr",
  "/en/pricing",
  "/en/accountants",
  "/en/demo",
  "/en/start/trial",
  "/en/start/accountant",
];

test("unknown path → website 404 with search and key links, inside the site layout", async ({
  page,
}) => {
  const response = await page.goto("/en/no-such-page");
  expect(response?.status()).toBe(404);
  await expect(page.getByTestId("web-not-found")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("We couldn't find that page");
  await expect(page.getByTestId("key-links").getByRole("link")).toHaveCount(6);
  await expect(page.getByRole("banner")).toBeVisible();
  await expect(page.getByRole("contentinfo")).toBeVisible();
  await page.getByRole("searchbox", { name: "Search the Numo9 site" }).fill("payroll");
  await expect(
    page.getByTestId("search-results").getByRole("link", { name: "Payroll" }),
  ).toHaveAttribute("href", "/en/products/payroll");
  await page.getByRole("searchbox").fill("tarifs");
  await expect(
    page.getByTestId("search-results").getByRole("link", { name: "Pricing" }),
  ).toBeVisible();
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
});

test("French 404 speaks French", async ({ page }) => {
  await page.goto("/fr/nulle-part");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  await expect(page.getByTestId("key-links").getByRole("link").first()).toHaveAttribute(
    "href",
    "/fr",
  );
});

test("locale aliases redirect: /EN-CA/pricing → /en/pricing", async ({ request }) => {
  const response = await request.get("/EN-CA/pricing", { maxRedirects: 0 });
  expect(response.status()).toBe(301);
  expect(response.headers().location).toMatch(/\/en\/pricing$/);
});

test("no dead ends: every internal link answers a page or the website 404 with ways out", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  const links = new Set<string>();
  for (const path of PAGES) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const hrefs = await page
      .locator("a[href^='/']")
      .evaluateAll((anchors) =>
        anchors.map((a) => (a as HTMLAnchorElement).getAttribute("href") ?? ""),
      );
    expect(hrefs.length).toBeGreaterThan(5); // every page offers ways on
    for (const href of hrefs) links.add(href.split("#")[0]!);
  }
  const notYetBuilt: string[] = [];
  for (const href of [...links].filter(
    (h) => h && !h.startsWith("/login") && !h.startsWith("/o/"),
  )) {
    const response = await request.get(href);
    expect([200, 404], href).toContain(response.status());
    if (response.status() === 404) {
      const body = await response.text();
      expect(body, `${href} must be the website 404`).toContain("key-links");
      notYetBuilt.push(href);
    }
  }
  test.info().annotations.push({
    type: "pages built by later parts (website 404 until then)",
    description: notYetBuilt.sort().join(", "),
  });
});
