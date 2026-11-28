import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { BATCH, ORG, batch } from "./payment-batches-fixtures";

/**
 * E-06-T13 — an EFT batch: "Generate EFT file" shows the file with its creation number and
 * SHA-256 checksum, the download link fetches the CPA 005 file, "Mark as sent" and "Confirm with
 * the bank" move the status. Server side: backend/tests/test_payment_batches_api.py
 * (test_eft_flow), test_cpa005_writer.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

const SHA = "ab".repeat(32);
const FILE = "CPA005-20260625-0001.txt";

test("generate, download, mark as sent and confirm an EFT batch", async ({ page }) => {
  await mockCsrf(page);
  let state = batch();
  const generated = {
    status: "generated",
    file_name: FILE,
    file_sha256: SHA,
    file_creation_number: 1,
    generated_at: "2026-06-24T15:00:00Z",
  };
  await page.route(`**/api/v1/o/${ORG}/payment-batches/${BATCH}**`, (r) => {
    const path = new URL(r.request().url()).pathname;
    if (path.endsWith("/file"))
      return r.fulfill({
        body: "A000000001AB12345678".padEnd(1464) + "\r\n",
        headers: {
          "Content-Type": "text/plain",
          "Content-Disposition": `attachment; filename="${FILE}"`,
          "X-Checksum-SHA256": SHA,
        },
      });
    if (path.endsWith("/generate")) state = batch(generated);
    if (path.endsWith("/mark-sent")) state = batch({ ...generated, status: "sent" });
    if (path.endsWith("/confirm")) state = batch({ ...generated, status: "confirmed" });
    return r.fulfill({ json: state });
  });
  await page.goto(`/o/${ORG}/purchases/payment-batches/${BATCH}`);
  await expect(page.locator("[data-batch-status]")).toHaveText("Draft");
  await page.getByRole("button", { name: "Generate EFT file" }).click();
  await expect(page.locator("[data-batch-status]")).toHaveText("File ready");
  await expect(page.locator("[data-checksum]")).toContainText(SHA);
  await expect(page.getByText("File creation number 0001")).toBeVisible();
  await expectAccessible(page);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: `Download ${FILE}` }).click(),
  ]);
  expect(download.suggestedFilename()).toBe(FILE);
  await page.getByRole("button", { name: "Mark as sent" }).click();
  await expect(page.locator("[data-batch-status]")).toHaveText("Sent to the bank");
  await page.getByRole("button", { name: "Confirm with the bank" }).click();
  await expect(page.locator("[data-batch-status]")).toHaveText("Confirmed");
  await expect(page.getByRole("button", { name: "Cancel batch" })).toHaveCount(0);
});
