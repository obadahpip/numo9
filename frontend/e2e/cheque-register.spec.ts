import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";
import { ORG, cheque } from "./payment-batches-fixtures";

/**
 * E-06-T14 — the cheque register: status chips (a printed cheque older than 180 days shows
 * Stale-dated), the print preview at 100 %, the void dialog that refuses to void without a
 * reason, and bulk "Mark cleared". Server side: backend/tests/test_payment_batches_api.py,
 * test_cheque_void_reprint.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("void needs a reason; preview, stale chip and mark cleared", async ({ page }) => {
  await mockCsrf(page);
  const rows = [
    cheque(1001),
    cheque(1002, { amount: "75.00" }),
    cheque(990, { date: "2025-11-01", stale: true }),
    cheque(980, { status: "void", void_reason: "Lost in the mail" }),
  ];
  const voids: Record<string, unknown>[] = [];
  const cleared: Record<string, unknown>[] = [];
  await page.route(`**/api/v1/o/${ORG}/cheques?*`, (r) =>
    r.fulfill({
      json: {
        count: rows.length,
        page: 1,
        pages: 1,
        counts: { issued: 0, printed: 3, cleared: 0, void: 1, stale: 0 },
        presets: [{ key: "generic", label: "Generic CSV (with headers)" }],
        results: rows,
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/cheques`, (r) =>
    r.fulfill({
      json: {
        count: rows.length,
        page: 1,
        pages: 1,
        counts: { issued: 0, printed: 3, cleared: 0, void: 1, stale: 0 },
        presets: [],
        results: rows,
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/cheques/*/pdf`, (r) =>
    r.fulfill({ body: "%PDF-1.4\n%%EOF\n", headers: { "Content-Type": "application/pdf" } }),
  );
  await page.route(`**/api/v1/o/${ORG}/cheques/*/void`, (r) => {
    voids.push(jsonBody(r));
    rows[0] = cheque(1001, { status: "void", void_reason: "Printer jam" });
    return r.fulfill({ json: rows[0] });
  });
  await page.route(`**/api/v1/o/${ORG}/cheques/mark-cleared`, (r) => {
    cleared.push(jsonBody(r));
    rows[1] = cheque(1002, { amount: "75.00", status: "cleared", cleared_on: "2026-06-30" });
    return r.fulfill({ json: { results: [rows[1]] } });
  });
  await page.goto(`/o/${ORG}/purchases/cheques`);
  const row = (n: string) => page.locator(`[data-cheque="${n}"]`);
  await expect(row("000990").locator("[data-cheque-status]")).toHaveText("Stale-dated");
  await expect(row("000980").locator("[data-cheque-status]")).toHaveText("Void");
  await expect(row("000980").getByRole("button", { name: "Void" })).toHaveCount(0);

  await row("001001").getByRole("button", { name: "Preview" }).click();
  const preview = page.getByRole("dialog", { name: "Cheque 001001" });
  await expect(preview.locator("[data-cheque-preview]")).toHaveAttribute(
    "src",
    /^blob:.*#zoom=100$/,
  );
  await expectAccessible(page);
  await preview.getByRole("button", { name: "Close" }).first().click();

  await row("001001").getByRole("button", { name: "Void" }).click();
  const dialog = page.getByRole("dialog", { name: "Void cheque 001001?" });
  await dialog.getByRole("button", { name: "Void cheque 001001" }).click();
  await expect(dialog.getByRole("alert")).toHaveText("Say why the cheque is voided.");
  expect(voids).toEqual([]); // nothing sent without a reason
  await dialog.getByRole("textbox", { name: "Reason (required)" }).fill("Printer jam");
  await dialog.getByRole("button", { name: "Void cheque 001001" }).click();
  await expect(page.getByText("Cheque 001001 is void.")).toBeVisible();
  expect(voids).toEqual([{ reason: "Printer jam" }]);
  await expect(row("001001").locator("[data-cheque-status]")).toHaveText("Void");

  await row("001002").getByRole("checkbox", { name: "Select cheque 001002" }).click();
  await page.getByRole("button", { name: "Mark 1 cheque cleared" }).click();
  await expect(page.getByText("1 cheque marked cleared.")).toBeVisible();
  expect(cleared).toEqual([{ cheques: [rows[1]!.id] }]);
  await expect(row("001002").locator("[data-cheque-status]")).toHaveText("Cleared");
});
