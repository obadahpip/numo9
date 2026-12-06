import { expect, test } from "@playwright/test";

import { expectAccessible } from "./auth-helpers";

/**
 * W-01-T32 — developer portal `/developers` (public, no sign-in): quick start with curl /
 * Python / JavaScript, authentication and webhooks guides, the reference rendered from the
 * OpenAPI document, changelog with the deprecation policy; navigation between the pages; axe
 * clean; phone width without horizontal scroll.
 */
const DOC = {
  openapi: "3.1.0",
  paths: {
    "/api/public/v1/invoices": {
      get: {
        operationId: "invoices_list",
        summary: "Invoices",
        description: "Invoices. Keyset-paginated: pass next_cursor back as cursor.",
        tags: ["Invoices"],
        parameters: [{ name: "cursor" }, { name: "limit" }],
        responses: { "200": {}, "401": {}, "402": {} },
      },
    },
  },
  webhooks: { "invoice.revised": { post: { description: "A posted invoice was changed." } } },
};

test("portal pages: quick start, guides, reference, changelog", async ({ page }) => {
  await page.route("**/api/public/v1/openapi.json", (r) => r.fulfill({ json: DOC }));
  await page.goto("/developers");
  await expect(page.getByRole("heading", { level: 1, name: "Build on your books" })).toBeVisible();
  await expect(page.locator("[data-code]").first()).toContainText("Authorization: Bearer");
  await page.getByRole("tab", { name: "Python" }).click();
  await expect(page.getByRole("tabpanel")).toContainText("next_cursor");
  await expectAccessible(page);

  await page.getByRole("link", { name: "Webhooks" }).click();
  await expect(page).toHaveURL(/\/developers\/webhooks$/);
  await expect(page.getByRole("tabpanel")).toContainText("compare_digest");
  await page.getByRole("tab", { name: "JavaScript" }).click();
  await expect(page.getByRole("tabpanel")).toContainText("timingSafeEqual");

  await page.getByRole("link", { name: "Authentication" }).click();
  await expect(page.getByText(/code_challenge_method=S256/)).toBeVisible();

  await page.getByRole("link", { name: "API reference" }).click();
  await expect(page.locator('[data-operation="invoices_list"]')).toContainText(
    "/api/public/v1/invoices",
  );
  await expect(page.locator('[data-webhook="invoice.revised"]')).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("link", { name: "Changelog and deprecation" }).click();
  await expect(page.getByText(/Sunset:/)).toBeVisible();
});

test("phone width: no horizontal scroll on the quick start", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/developers");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);
});
