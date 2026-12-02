import { expect, test } from "@playwright/test";

import { ORG, captureItem, captureList, captureRow, itemId } from "../src/capture/fixtures";
import { expectAccessible } from "./auth-helpers";
import { CAPTURE_API, mockCaptureBasics } from "./capture-fixtures";

/**
 * E-05-T21 — @gap-32 (xero_teardown §5.7: Xero's documents have no period tagging and its
 * extraction shows no confidence). In Numo9 every captured field shows its confidence — a dot and
 * a word, never colour alone — on the review screen and in the capture inbox, and the document's
 * period and tax year (tagged on the file from its date) are shown under the date. API half:
 * backend/tests/test_capture_gap32.py.
 */
test("@gap-32 confidence is shown per field and the period tag under the date", async ({
  page,
}) => {
  await mockCaptureBasics(page);
  const item = captureItem(1);
  await page.route(`${CAPTURE_API}?tab=*`, (r) =>
    r.fulfill({
      json: captureList([
        captureRow(1, { band: "low", min_confidence: "0.410" }),
        captureRow(2, { band: "medium", min_confidence: "0.740" }),
        captureRow(3),
      ]),
    }),
  );
  await page.route(`${CAPTURE_API}/${itemId(1)}`, (r) => r.fulfill({ json: item }));

  await page.goto(`/o/${ORG}/purchases/capture`);
  const rows = page.getByTestId("capture-list").locator("tbody tr");
  await expect(rows.nth(0).locator("[data-confidence]")).toHaveText("Low");
  await expect(rows.nth(1).locator("[data-confidence]")).toHaveText("Medium");
  await expect(rows.nth(2).locator("[data-confidence]")).toHaveText("High");

  await page.goto(`/o/${ORG}/purchases/capture/${itemId(1)}`);
  const fields = page.locator("[data-field]");
  await expect(fields).toHaveCount(item.fields.length);
  for (const field of item.fields) {
    const dot = page.locator(`[data-field="${field.name}"] [data-confidence]`);
    await expect(dot).toHaveText({ high: "High", medium: "Medium", low: "Low" }[field.band]);
    await expect(dot).toHaveAttribute("title", new RegExp(`\\(${field.confidence}\\)$`));
  }
  await expect(page.getByTestId("period-tag")).toHaveText("Period 2026-11 · tax year 2026");
  await expectAccessible(page);
});
