import { expect, test } from "@playwright/test";

/**
 * X-03-T09 — header/footer toggle lands on the translated equivalent; first-visit suggestion by
 * the browser's language, dismissible, never a redirect; the choice persists in the cookie.
 */
test.describe("French browser on an English page", () => {
  test.use({ locale: "fr-CA" });

  test("suggests French without redirecting, and remembers 'stay'", async ({ page, context }) => {
    await page.goto("/en/pricing");
    expect(new URL(page.url()).pathname).toBe("/en/pricing"); // no forced redirect
    const banner = page.getByTestId("language-suggestion");
    await expect(banner).toContainText("Ce site est aussi offert en français.");
    await expect(banner.getByRole("link")).toHaveAttribute("href", "/fr/tarifs");
    await banner.getByRole("button", { name: "Rester en anglais" }).click();
    await expect(banner).toBeHidden();
    const cookies = await context.cookies();
    expect(cookies.find((c) => c.name === "numo9_locale")?.value).toBe("en-CA");
    await page.reload();
    await expect(page.getByTestId("language-suggestion")).toBeHidden();
  });
});

test("header toggle lands on the translated page and keeps the choice", async ({
  page,
  context,
}) => {
  await page.goto("/en/products/payroll");
  await page.getByRole("banner").getByRole("link", { name: "Français" }).click();
  await expect(page).toHaveURL(/\/fr\/produits\/paie$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  const cookies = await context.cookies();
  expect(cookies.find((c) => c.name === "numo9_locale")?.value).toBe("fr-CA");
  await page.getByRole("contentinfo").getByRole("link", { name: "English" }).click();
  await expect(page).toHaveURL(/\/en\/products\/payroll$/);
});
