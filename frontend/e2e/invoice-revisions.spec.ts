import { expect, test } from "@playwright/test";

import { expectAccessible } from "./auth-helpers";
import { INVOICE, ORG, mockRevisions } from "./invoice-revisions-fixtures";

/**
 * D-03b — revising a posted invoice through the UI (§3.4 flow 2): open 101 → Edit → the notice
 * → change a line → reason (required, chips) → Save revision. Server side:
 * backend/tests/test_invoice_revisions_api.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("Edit opens revision mode; no reason, no save (T18)", async ({ page }) => {
  const state = await mockRevisions(page);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page
    .getByRole("toolbar", { name: "Invoice actions" })
    .getByRole("button", {
      name: "Edit",
    })
    .click();
  const mode = page.getByRole("region", { name: "Revising invoice 101" });
  await expect(mode).toContainText(
    "Editing a posted invoice creates revision 101-1. The original stays in history.",
  );
  await expectAccessible(page);

  await page.getByRole("button", { name: "Save revision" }).click();
  const reason = mode.getByRole("textbox", { name: "Reason for the revision" });
  await expect(reason).toBeFocused();
  await expect(reason).toHaveAttribute("aria-invalid", "true");
  await expect(mode).toContainText("Say why the invoice is revised.");
  expect(state.saves).toEqual([]);
  expect(state.previews).toBe(0);

  await mode.getByRole("button", { name: "Quantity" }).click();
  await expect(reason).toHaveValue("Quantity");
});

test("the confirmation shows the server's deltas, then saves 101-1 (T19)", async ({ page }) => {
  const state = await mockRevisions(page);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page.getByRole("button", { name: "Edit" }).click();
  const price = page.getByRole("textbox", { name: "Unit price, line 1" });
  await price.fill("226");
  await page.getByRole("button", { name: "Price correction" }).click();
  await page.getByRole("button", { name: "Save revision" }).click();

  const dialog = page.getByRole("dialog", { name: "Save revision 101-1?" });
  await expect(dialog.getByRole("list", { name: "Ledger changes" })).toHaveAttribute(
    "data-revision-deltas",
    "AR for Acme −113.00 · GST/HST −13.00 · Reverses JE 1045 · Posts JE 1046",
  );
  await expect(dialog.getByRole("button", { name: "Back to editing" })).toBeFocused();
  await expectAccessible(page);
  expect(state.saves).toEqual([]);

  await dialog.getByRole("button", { name: "Save revision 101-1" }).click();
  await expect(
    page.getByText("Revision 101-1 saved. The previous version stays in history."),
  ).toBeVisible();
  expect(state.saves).toHaveLength(1);
  expect(state.saves[0]!.ifMatch).toBe('"v4"');
  expect(state.saves[0]!.body).toMatchObject({ reason: "Price correction" });
});
