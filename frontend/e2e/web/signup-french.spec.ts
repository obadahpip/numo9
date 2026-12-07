import { expect, test } from "@playwright/test";

import { mockCsrf, PENDING_VERIFY } from "./helpers";

/**
 * X-03-T10 — French sign-up funnels, timed: from the French accountant page to "check your email"
 * with `locale: "fr-ca"` sent to account creation and French remembered for the next screens,
 * well under two minutes (the backend side — French user, verification email, French first app
 * response — is covered by backend/tests/test_website_signup_french.py).
 */
test("French accountant funnel → account created with locale fr-ca, in under 2 minutes", async ({
  page,
  context,
}) => {
  const started = Date.now();
  await mockCsrf(page);
  const bodies: Record<string, unknown>[] = [];
  await page.route("**/_allauth/browser/v1/auth/signup", async (route) => {
    bodies.push(route.request().postDataJSON() as Record<string, unknown>);
    await route.fulfill({ status: 401, json: PENDING_VERIFY });
  });
  await page.goto("/fr/commencer/comptable");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr-CA");
  await page.getByLabel("Votre nom").fill("Élise Tremblay");
  await page.getByLabel("Courriel").fill("elise@cabinet.ca");
  await page.getByLabel("Mot de passe").fill("correct horse battery 42");
  await page.getByRole("button", { name: "Continuer" }).click();
  await page.getByLabel("Nom du cabinet").fill("Cabinet Tremblay CPA");
  await page.getByLabel("Province ou territoire").selectOption("QC");
  await page.getByRole("button", { name: "Créer mon cabinet" }).click();
  await expect(page.getByTestId("funnel-sent")).toContainText("elise@cabinet.ca");
  expect(bodies).toHaveLength(1);
  expect(bodies[0]).toMatchObject({ path: "accountant", locale: "fr-ca" });
  const cookies = await context.cookies();
  expect(cookies.find((c) => c.name === "numo9_locale")?.value).toBe("fr-CA");
  expect(Date.now() - started).toBeLessThan(120_000);
});
