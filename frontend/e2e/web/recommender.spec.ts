import { expect, test } from "@playwright/test";

/** Q-01-T13 — the package recommender on the pricing page (live sample packages). */
test("three answers suggest a package and highlight its card", async ({ page }) => {
  await page.goto("/en/pricing");
  const recommender = page.getByTestId("recommender");
  await recommender.getByRole("group", { name: "Do you pay employees?" }).getByText("Yes").click();
  await recommender
    .getByRole("group", { name: /keep in stock/ })
    .getByText("No")
    .click();
  await recommender
    .getByRole("group", { name: /GST\/HST or QST/ })
    .getByText("Yes")
    .click();
  await expect(page.getByTestId("recommendation")).toContainText("We suggest Growth (sample).");
  await expect(page.locator('[data-package="growth"]')).toHaveAttribute("data-suggested", "true");
});
