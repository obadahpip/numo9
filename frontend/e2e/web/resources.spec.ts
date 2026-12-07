import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

import { seed, seedPage } from "./fixtures/cms-seed";

/**
 * Q-01-T19 — Resources (blog list + article template), About, Contact and the legal template
 * render from the CMS (the mock public API serves the backend's initial page set and
 * `fixtures/cms-extra.json`: one published legal page and a fixture article).
 */
const extra = JSON.parse(
  readFileSync(new URL("./fixtures/cms-extra.json", import.meta.url), "utf8"),
) as {
  blog: {
    slug: string;
    title: string;
    status: string;
    locale: string;
    published_at: string | null;
  }[];
};

const published = [...seed.blog, ...extra.blog]
  .filter((p) => p.status === "published" && p.locale === "en-ca")
  .sort((a, b) =>
    ((b as { published_at?: string }).published_at ?? "").localeCompare(
      (a as { published_at?: string }).published_at ?? "",
    ),
  );

async function noBlockingAxe(page: import("@playwright/test").Page) {
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
}

test("resources list: published articles only, newest first → article template", async ({
  page,
}) => {
  await page.goto("/en/resources");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Resources");
  const titles = page.getByTestId("resources-list").getByRole("heading", { level: 2 });
  await expect(titles).toHaveText(published.map((p) => p.title));
  await expect(page.getByText("Draft article")).toHaveCount(0);
  await noBlockingAxe(page);

  await page.getByRole("link", { name: "Fixture article for the website suite" }).click();
  await expect(page).toHaveURL(/\/en\/resources\/fixture-article$/);
  const article = page.getByTestId("article");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Fixture article for the website suite",
  );
  await expect(article).toContainText("Published November 2, 2026 · By Numo9 team");
  await expect(article.getByRole("link", { name: "packages" })).toHaveAttribute(
    "href",
    "/en/pricing",
  );
  await expect(page).toHaveTitle("Fixture article for the website suite · Numo9");
  await noBlockingAxe(page);
  await page.getByRole("link", { name: "All resources" }).click();
  await expect(page).toHaveURL(/\/en\/resources$/);
});

test("draft or unknown article → the website 404", async ({ page }) => {
  expect((await page.goto("/en/resources/draft-article"))?.status()).toBe(404);
  expect((await page.goto("/en/resources/no-such-article"))?.status()).toBe(404);
});

test("French resources list the French articles (X-03-T06) under French slugs", async ({
  page,
}) => {
  await page.goto("/fr/ressources");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  await expect(
    page.locator('a[href="/fr/ressources/reviser-factures-plutot-qu-annuler"]').first(),
  ).toBeVisible();
});

test("about renders the CMS page under its own h1", async ({ page }) => {
  const about = seedPage("about");
  await page.goto("/en/about");
  const main = page.locator("main#main");
  await expect(main).toHaveAttribute("data-source", "cms");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(about.title);
  await expect(main).toContainText("numbers build a brighter tomorrow");
  await expect(main.locator('[data-block-type="cta"] a').first()).toHaveAttribute(
    "href",
    "/en/start/trial",
  );
  await noBlockingAxe(page);
});

test("contact: routes and the contact form (Q-02-T07)", async ({ page }) => {
  const hasCmsContact = seed.pages.some((p) => p.key === "contact");
  await page.goto("/en/contact");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Contact us");
  await expect(page.locator("main#main")).toHaveAttribute(
    "data-source",
    hasCmsContact ? "cms" : "fallback",
  );
  const ways = page.getByTestId("contact-ways");
  await expect(ways.getByRole("link", { name: "Try the demo" })).toHaveAttribute(
    "href",
    "/en/demo",
  );
  await expect(ways.getByRole("link", { name: "For accountants" })).toHaveAttribute(
    "href",
    "/en/accountants",
  );
  await expect(ways.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  const form = page.getByTestId("lead-form-contact");
  await expect(form.getByRole("heading", { name: "Send us a message" })).toBeVisible();
  await expect(form.getByLabel("Your name")).toBeVisible();
  await noBlockingAxe(page);
});

test("legal template: a published legal page from the CMS", async ({ page }) => {
  await page.goto("/en/legal/cookies");
  const main = page.locator("main#main");
  await expect(main).toHaveAttribute("data-source", "cms");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Cookie policy");
  await expect(page.getByTestId("legal-updated")).toHaveText("Last updated December 1, 2026");
  await expect(main.getByRole("link", { name: "privacy policy" })).toHaveAttribute(
    "href",
    "/en/legal/privacy",
  );
  const nav = page.getByRole("navigation", { name: "Legal pages" });
  await expect(nav.getByRole("link")).toHaveCount(5);
  await expect(nav.getByRole("link", { name: "Cookies" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator('meta[name="robots"]')).toHaveCount(0);
  await noBlockingAxe(page);
});

for (const doc of ["terms", "privacy", "acceptable-use", "security"]) {
  test(`legal template: ${doc} not published yet → "being finalised", not indexed`, async ({
    page,
  }) => {
    const response = await page.goto(`/en/legal/${doc}`);
    expect(response?.status()).toBe(200);
    await expect(page.locator("main#main")).toHaveAttribute("data-source", "pending");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByTestId("legal-pending")).toContainText("This page is being finalised");
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
    await noBlockingAxe(page);
  });
}

test("an unknown legal page is the website 404", async ({ page }) => {
  expect((await page.goto("/en/legal/refunds"))?.status()).toBe(404);
});

test("footer legal links all answer 200 (no dead ends)", async ({ page, request }) => {
  await page.goto("/en");
  const hrefs = await page
    .getByRole("contentinfo")
    .locator('a[href^="/en/"]')
    .evaluateAll((links) => links.map((a) => a.getAttribute("href")));
  expect(hrefs.length).toBeGreaterThan(8);
  for (const href of hrefs) {
    expect((await request.get(href!)).status(), href!).toBe(200);
  }
});
