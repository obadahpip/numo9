import { expect, test } from "@playwright/test";

/**
 * Q-01-T07 — with the live API (mock with sample packages) the pricing page shows the live
 * catalogue and no "Prices as of" note.
 */
test("live catalogue → packages from the API, no snapshot note", async ({ page }) => {
  await page.goto("/en/pricing");
  await expect(page.getByRole("heading", { name: "Growth (sample)" }).first()).toBeVisible();
  await expect(page.getByTestId("prices-as-of")).toHaveCount(0);
});
