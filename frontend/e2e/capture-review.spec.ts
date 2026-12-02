import { expect, test } from "@playwright/test";

import { ORG, captureItem, itemId } from "../src/capture/fixtures";
import { expectAccessible } from "./auth-helpers";
import { CAPTURE_API, mockCaptureBasics } from "./capture-fixtures";

/**
 * E-05-T15 — split-view review with the document viewer and field-region highlight, on a mocked
 * API (shape: backend/numo9/capture/api.py, tested in backend/tests/test_capture_api.py).
 * Acceptance: clicking a field highlights the region it was read from — on its own page.
 */
const ITEM = captureItem(1);

test("clicking a field highlights the region it was read from (T15)", async ({ page }) => {
  await mockCaptureBasics(page);
  await page.route(`${CAPTURE_API}/${itemId(1)}`, (r) => r.fulfill({ json: ITEM }));
  await page.goto(`/o/${ORG}/purchases/capture/${itemId(1)}`);
  await expect(page.getByRole("heading", { name: /Review receipt/ })).toBeVisible();
  await expect(page.getByRole("img", { name: "Page 1 of receipt-01.pdf" })).toBeVisible();

  await page.getByLabel("Date", { exact: true }).click();
  const highlight = page.getByTestId("region-highlight");
  await expect(highlight).toBeVisible();
  await expect(highlight).toHaveAttribute("aria-label", "Where Date was read");
  await expect(highlight).toHaveAttribute("style", /top: 26%/);

  // the total was read on page 2: the viewer turns the page
  await page.getByLabel("Total", { exact: true }).click();
  await expect(page.getByTestId("page-of")).toHaveText("Page 2 of 2");
  await expect(highlight).toHaveAttribute("data-page", "2");
  await expect(page.getByRole("img", { name: "Page 2 of receipt-01.pdf" })).toBeVisible();

  // a field read from no region (the currency) highlights nothing
  await page.getByLabel("Currency", { exact: true }).click();
  await expect(highlight).toHaveCount(0);

  // viewer tools
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect(page.getByTestId("zoom-level")).toHaveText("125 %");
  await page.getByRole("button", { name: "Rotate" }).click();
  await expect(page.locator("[data-rotation]")).toHaveAttribute("data-rotation", "90");
  await page.getByRole("button", { name: "Previous page" }).click();
  await expect(page.getByTestId("page-of")).toHaveText("Page 1 of 2");
  await expectAccessible(page);
});

test("the review shows the totals check, notes and a failed reading (T15)", async ({ page }) => {
  await mockCaptureBasics(page);
  const failed = captureItem(2, {
    status: "failed",
    status_label: "Read failed — enter manually",
    error_message: "Reading the file took too long. Fill in the form yourself or try again.",
    fields: [],
    checks: { totals: "mismatch", subtotal: "50.00", tax_total: "6.50", total: "57.50" },
    notes: [{ code: "rotated", message: "The picture was turned upright before reading." }],
  });
  await page.route(`${CAPTURE_API}/${itemId(2)}`, (r) => r.fulfill({ json: failed }));
  await page.goto(`/o/${ORG}/purchases/capture/${itemId(2)}`);
  const alert = page.getByRole("alert").filter({ hasText: "Read failed" });
  await expect(alert).toContainText("Read failed — enter manually");
  await expect(alert).toContainText("took too long");
  await expect(page.getByRole("note")).toHaveText("50.00 + 6.50 ≠ 57.50: check the amounts.");
  await expect(page.getByText("The picture was turned upright before reading.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Read again" })).toBeVisible();
});
