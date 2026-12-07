import { expect, test } from "@playwright/test";

import { blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

/** Q-01-T09 — home page sections, CTAs, live founding band (mock API: 412 of 1,000). */
test("home: hero CTAs, five products, differentiators, accountant band, founding band", async ({
  page,
}) => {
  await page.goto("/en");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Canadian books, taxes and payroll in one place.",
  );
  const hero = page.getByTestId("home-hero");
  await expect(hero.getByRole("link", { name: "Start free trial" })).toHaveAttribute(
    "href",
    "/en/start/trial",
  );
  await expect(hero.getByRole("link", { name: "Try the demo" })).toHaveAttribute(
    "href",
    "/en/demo",
  );
  await expect(page.getByTestId("home-products").getByRole("link")).toHaveCount(5);
  await expect(page.getByTestId("home-why").getByRole("listitem")).toHaveCount(4);
  await expect(page.getByTestId("home-accountants").getByRole("link")).toHaveAttribute(
    "href",
    "/en/accountants",
  );
  await expect(page.getByTestId("home-founding")).toContainText(
    "412 of 1,000 founding places left",
  );
  await expect(page.getByTestId("home-testimonials")).toHaveCount(0); // no genuine quotes yet
  const findings = blocking(await runAxe(page));
  expect(findings, describeFindings(findings)).toEqual([]);
});

test("home in French", async ({ page }) => {
  await page.goto("/fr");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  await expect(page.getByTestId("home-founding")).toContainText("412");
  await expect(page.getByTestId("home-hero").getByRole("link").first()).toHaveAttribute(
    "href",
    "/fr/commencer/essai",
  );
});
