import { expect, test, type Page } from "@playwright/test";

import { LUNCHES, ORG, SECTIONS, SUNDRY, allMapped, mappings } from "../src/tax/gifi/fixtures";
import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * G-07-T09 — the GIFI mapper on a mocked API (server side: backend/tests/test_gifi_api.py):
 * two panes, "Unmapped: n" with the unmapped filter on by default, bulk map from the GIFI tree,
 * the count updates live from the map answer, accept suggestions.
 */
const API = `**/api/v1/o/${ORG}/tax/gifi`;

async function mockMapper(page: Page) {
  await mockCsrf(page);
  const posts: Record<string, unknown>[] = [];
  let mapped = false;
  await page.route(`${API}/codes**`, (route) => route.fulfill({ json: { sections: SECTIONS } }));
  await page.route(`${API}/mappings**`, async (route) => {
    if (route.request().method() === "POST") {
      const body = jsonBody(route);
      posts.push(body);
      mapped = true;
      const items = body.items as { account: string; gifi: string }[];
      await route.fulfill({
        json: {
          results: items.map((item) => ({ account: item.account, ok: true, gifi: item.gifi })),
          unmapped_count: 0,
        },
      });
      return;
    }
    await route.fulfill({ json: mapped ? allMapped() : mappings() });
  });
  return posts;
}

test("bulk map from the tree; the unmapped count updates live", async ({ page }) => {
  const posts = await mockMapper(page);
  await page.goto(`/o/${ORG}/tax/gifi`);
  await expect(page.getByRole("heading", { level: 1, name: "GIFI mapping" })).toBeVisible();
  await expect(page.getByTestId("gifi-unmapped")).toHaveText("Unmapped: 2");
  await expect(page.getByRole("switch", { name: "Unmapped only" })).toBeChecked();
  await expect(page.getByTestId("gifi-account-6010")).toHaveCount(0);
  await expect(page.getByTestId("gifi-suggestion-6995")).toHaveText(
    "Suggested: 8523 Meals and entertainment",
  );
  await expectAccessible(page);
  await page.getByRole("checkbox", { name: "Select 6995 Meals – team lunches" }).click();
  await page.getByRole("checkbox", { name: "Select 6996 Sundry" }).click();
  await page.getByRole("button", { name: "Map to 9270 Other expenses" }).click();
  await expect(page.getByTestId("gifi-unmapped")).toHaveText("Unmapped: 0");
  expect(posts).toEqual([
    {
      effective_from: null,
      items: [
        { account: LUNCHES.id, gifi: "9270" },
        { account: SUNDRY.id, gifi: "9270" },
      ],
    },
  ]);
  await expect(page.getByTestId("gifi-notice")).toContainText("2 accounts mapped.");
  await expect(page.getByTestId("gifi-account-6010")).toBeVisible();
});

test("accept suggestions maps each account to its suggested code", async ({ page }) => {
  const posts = await mockMapper(page);
  await page.goto(`/o/${ORG}/tax/gifi`);
  await page.getByRole("checkbox", { name: "Select all shown accounts" }).click();
  await page.getByRole("button", { name: "Accept 2 suggestions" }).click();
  await expect(page.getByTestId("gifi-unmapped")).toHaveText("Unmapped: 0");
  expect(posts[0]?.items).toEqual([
    { account: LUNCHES.id, gifi: "8523" },
    { account: SUNDRY.id, gifi: "9270" },
  ]);
});
