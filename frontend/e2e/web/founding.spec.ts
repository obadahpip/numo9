import { expect, test } from "@playwright/test";

/** Q-01-T12 — founding counter = U-08 value (mock API: 412 of 1,000), closed state, live refresh. */
test("counter shows the U-08 value on the pricing page and the home band", async ({ page }) => {
  await page.route("**/api/v1/public/founding", (route) =>
    route.fulfill({ json: { total: 1000, allocated: 588, remaining: 412, complete: false } }),
  );
  await page.goto("/en/pricing");
  await expect(page.getByTestId("founding-counter")).toContainText(
    "412 of 1,000 founding places left",
  );
  await page.goto("/en");
  const band = page.getByTestId("home-founding");
  await expect(band).toContainText("412 of 1,000 founding places left");
  await expect(band.getByRole("meter", { name: "Founding places taken" })).toHaveAttribute(
    "aria-valuenow",
    "588",
  );
});

test("the browser refresh switches to the closed state when U-08 reports 0 left", async ({
  page,
}) => {
  await page.route("**/api/v1/public/founding", (route) =>
    route.fulfill({ json: { total: 1000, allocated: 1000, remaining: 0, complete: true } }),
  );
  await page.goto("/en");
  const band = page.getByTestId("home-founding");
  await expect(band).toContainText("Founding offer complete");
  await expect(band.getByRole("link", { name: "See today's packages" })).toHaveAttribute(
    "href",
    "/en/pricing",
  );
});
