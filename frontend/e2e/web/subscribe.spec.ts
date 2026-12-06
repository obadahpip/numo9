import { expect, test } from "@playwright/test";

import { fillAccount, mockCsrf, PENDING_VERIFY } from "./helpers";

/**
 * Q-01-T17 — "Subscribe now" from pricing → sign-up → verify → /subscribe → U-04 Stripe Checkout.
 * Stripe is not reachable here: the checkout API answer and the Checkout page are mocked, so this
 * proves the path up to Stripe's page, not a completed test-mode subscription.
 */
const ORG = "6f0c1b52-2f6a-4c57-9a0e-0d6c7b1f3a11";

test("pricing → Subscribe now → … → Stripe Checkout for the chosen package", async ({ page }) => {
  await mockCsrf(page);
  await page.route("**/_allauth/browser/v1/auth/signup", (route) =>
    route.fulfill({ status: 401, json: PENDING_VERIFY }),
  );
  await page.route("**/_allauth/browser/v1/auth/email/verify", (route) =>
    route.fulfill({
      status: 200,
      json: { status: 200, data: {}, meta: { is_authenticated: true } },
    }),
  );
  await page.route("**/api/v1/me/organisations", (route) =>
    route.fulfill({
      json: [
        {
          id: ORG,
          name: "Refined Interiors Inc.",
          status: "trial",
          time_zone: "America/Toronto",
          membership: { role: "owner" },
          via_practices: [],
        },
      ],
    }),
  );
  const checkout: unknown[] = [];
  await page.route(`**/api/v1/o/${ORG}/billing/checkout`, async (route) => {
    checkout.push(route.request().postDataJSON());
    await route.fulfill({
      status: 201,
      json: { url: "https://checkout.stripe.com/c/pay/cs_test_q01", session_id: "cs_test_q01" },
    });
  });
  await page.route("https://checkout.stripe.com/**", (route) =>
    route.fulfill({ contentType: "text/html", body: "<title>Stripe Checkout (mock)</title>" }),
  );

  await page.goto("/en/pricing");
  await page.getByText("Yearly", { exact: true }).click();
  await page.getByRole("link", { name: "Subscribe now to Complete (sample)" }).click();
  await fillAccount(page);
  await page.getByLabel("Business name").fill("Refined Interiors Inc.");
  await page.getByLabel("Province or territory").selectOption("ON");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Create my account and continue to payment" }).click();
  await expect(page.getByText(/secure payment for the package you chose/)).toBeVisible();

  await page.goto("/verify/test-key");
  await page.getByRole("link", { name: "Continue to payment" }).click();
  await page.waitForURL("https://checkout.stripe.com/**");
  expect(checkout).toEqual([{ package: "complete", interval: "year" }]);
});
