import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

const snapshot = JSON.parse(
  readFileSync(new URL("../../src/web/catalogue/snapshot.json", import.meta.url), "utf8"),
) as {
  en: { as_of: string; founding: { remaining: number } };
  fr: { as_of: string };
};

/**
 * Q-01-T07 — static fallback: on the `down` server the public API is unreachable (closed port),
 * so the pricing page renders the build-time snapshot and says "Prices as of <date>".
 */
const longDate = (iso: string, locale: string) =>
  new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );

test("API down → snapshot rendered with 'Prices as of' (English)", async ({ page }) => {
  const response = await page.goto("/en/pricing");
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const note = page.getByTestId("prices-as-of");
  await expect(note).toBeVisible();
  await expect(note).toContainText(`Prices as of ${longDate(snapshot.en.as_of, "en-CA")}`);
  await expect(page.getByText("before GST/HST").first()).toBeVisible();
});

test("API down → French page shows the French snapshot note", async ({ page }) => {
  await page.goto("/fr/pricing");
  await expect(page.getByTestId("prices-as-of")).toContainText(
    longDate(snapshot.fr.as_of, "fr-CA"),
  );
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
});

test("API down → home still renders the founding band from the snapshot", async ({ page }) => {
  await page.goto("/en");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByTestId("home-founding")).toContainText(
    `${new Intl.NumberFormat("en-CA").format(snapshot.en.founding.remaining)} of`,
  );
});

test("CMS down → a product page still renders its catalogue copy (Q-01-T10)", async ({ page }) => {
  const response = await page.goto("/en/products/payroll");
  expect(response?.status()).toBe(200);
  await expect(page.locator("main#main")).toHaveAttribute("data-source", "fallback");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Payroll");
  await expect(page.getByTestId("product-hero").getByRole("link").first()).toHaveAttribute(
    "href",
    "/en/start/trial",
  );
});

test("CMS down → resources empty state, about fallback, legal 'being finalised' (Q-01-T19)", async ({
  page,
}) => {
  await page.goto("/en/resources");
  await expect(page.getByTestId("resources-empty")).toBeVisible();
  await page.goto("/en/about");
  await expect(page.locator("main#main")).toHaveAttribute("data-source", "fallback");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("About Numo9");
  await page.goto("/en/contact");
  await expect(page.getByTestId("contact-form-pending")).toBeVisible();
  await page.goto("/en/legal/privacy");
  await expect(page.getByTestId("legal-pending")).toBeVisible();
});
