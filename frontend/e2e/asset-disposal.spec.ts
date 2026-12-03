import { expect, test, type Page } from "@playwright/test";

import { CLASSES, DESK, ORG, TYPES, asset, overview, schedule } from "../src/assets/fixtures";
import { disposal, preview } from "../src/assets/disposals/fixtures";
import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * I-05-T10 — the disposal drawer on a mocked API (server side: backend/tests/
 * test_assets_disposal_api.py, where the posted disposal equals the preview): "Dispose…" on a
 * registered asset opens the drawer, the dual-book preview (accounting column, TAX BOOK column,
 * the summary sentence, the journal) shows the amounts, Post sends the previewed values and the
 * posted disposal shows the same amounts in the asset's disposal list, with Undo.
 */
const API = `**/api/v1/o/${ORG}`;

async function mockAsset(page: Page) {
  await mockCsrf(page);
  const calls: { method: string; path: string; body: Record<string, unknown> | null }[] = [];
  let posted = false;
  const record = (method: string, url: string, body: Record<string, unknown> | null) =>
    calls.push({ method, path: new URL(url).pathname, body });
  await page.route(`${API}/asset-types`, (r) => r.fulfill({ json: { results: TYPES } }));
  await page.route(`${API}/cca-classes*`, (r) => r.fulfill({ json: { results: CLASSES } }));
  await page.route(`${API}/assets/overview`, (r) => r.fulfill({ json: overview() }));
  await page.route(`${API}/assets/schedule-preview`, (r) => r.fulfill({ json: schedule() }));
  await page.route(`${API}/assets/${DESK}`, (r) =>
    r.fulfill({
      json: asset(
        posted
          ? { status: "disposed", can_edit: false, can_dispose: false }
          : { can_dispose: true },
      ),
    }),
  );
  await page.route(`${API}/assets/disposal-proceeds`, (r) => r.fulfill({ json: { results: [] } }));
  await page.route(`${API}/assets/disposals*`, (r) =>
    r.fulfill({
      json: {
        results: posted
          ? [disposal({ asset: { id: DESK, number: "FA-0001", name: "Reception desk" } })]
          : [],
      },
    }),
  );
  await page.route(`${API}/assets/${DESK}/dispose/preview`, (r) => {
    record("POST", r.request().url(), jsonBody(r));
    return r.fulfill({ json: preview() });
  });
  await page.route(`${API}/assets/${DESK}/dispose`, (r) => {
    record("POST", r.request().url(), jsonBody(r));
    posted = true;
    return r.fulfill({ status: 201, json: disposal() });
  });
  return calls;
}

test("dispose: the preview shows both books and the posted disposal has its amounts", async ({
  page,
}) => {
  const calls = await mockAsset(page);
  await page.goto(`/o/${ORG}/accounting/fixed-assets/${DESK}`);
  await page.getByRole("button", { name: "Dispose…" }).click();
  const drawer = page.getByRole("dialog", { name: /Dispose of FA-0001/ });
  await expect(drawer).toBeVisible();
  await drawer.getByLabel("Disposal date").fill("2026-06-15");
  await drawer.getByLabel("Proceeds (CAD)").fill("2000");
  await expect(drawer.getByRole("status")).toHaveText(
    "Accounting: loss 450.00 · Tax: reduces Class 8 UCC by 2,000.00",
  );
  const accounting = drawer.locator('[data-disposal-book="accounting"]');
  await expect(accounting).toContainText("$150.00");
  await expect(accounting).toContainText("$2,450.00");
  await expect(accounting).toContainText("($450.00)");
  const tax = drawer.locator('[data-disposal-book="tax"]');
  await expect(tax).toContainText("Tax book");
  await expect(tax).toContainText("$2,000.00");
  await expect(tax).toContainText("$7,000.00");
  await expect(drawer.locator("[data-disposal-journal] tbody tr")).toHaveCount(7);
  await expectAccessible(page);
  await drawer.getByRole("button", { name: "Post disposal" }).click();
  await expect(drawer).toBeHidden();
  // Preview = posted: the post sends the previewed values, and the list shows the same amounts.
  const previews = calls.filter((c) => c.path.endsWith("/dispose/preview"));
  const post = calls.find((c) => c.path.endsWith("/dispose"));
  expect(post?.body).toEqual(previews.at(-1)?.body);
  const list = page.locator("[data-disposal-list]");
  await expect(list).toContainText("($450.00)");
  await expect(list).toContainText("$2,000.00");
  await expect(list.getByRole("button", { name: "Undo disposal" })).toBeVisible();
  await expect(page.getByText("Disposal posted: journal JNL-0501.")).toBeVisible();
});
