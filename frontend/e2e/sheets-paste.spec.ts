import { expect, test, type Page } from "@playwright/test";

import { FakeSheetsServer, ORG, WORKBOOK_ID } from "../src/sheets/fixtures";
import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * L-01-T11 acceptance: 10,000 cells pasted (TSV, as Excel and Google Sheets put it on the
 * clipboard) in < 1 s — from the paste event to the last cell drawn — as one undo step and one
 * autosave patch. The sheets API is the in-memory FakeSheetsServer (rules are tested on the real
 * API in backend/tests/test_sheets_*).
 */
export async function mockSheets(page: Page, server = new FakeSheetsServer()) {
  await mockCsrf(page);
  await page.route(`**/api/v1/o/${ORG}/sheets/**`, async (route) => {
    const request = route.request();
    const body = request.postData() ? request.postDataJSON() : undefined;
    const answer = server.handle(request.method(), request.url(), body);
    await route.fulfill({ status: answer.status, json: answer.body });
  });
  return server;
}

test("10,000 cells from Excel paste in under a second, as one patch and one undo step", async ({
  page,
}) => {
  const server = await mockSheets(page);
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await expect(grid).toBeVisible();
  await grid.locator('[data-cell="0:0"]').click();

  const elapsed = await page.evaluate(async () => {
    const rows: string[] = [];
    for (let r = 0; r < 200; r += 1) {
      const cells: string[] = [];
      for (let c = 0; c < 50; c += 1)
        cells.push(r === 0 && c === 0 ? "Opening" : `${r * 50 + c}.25`);
      rows.push(cells.join("\t"));
    }
    const data = new DataTransfer();
    data.setData("text/plain", `${rows.join("\r\n")}\r\n`);
    const scroller = document.querySelector<HTMLElement>("[data-sheet-scroller]")!;
    const started = performance.now();
    scroller.dispatchEvent(
      new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }),
    );
    // Done when the name box shows the pasted range and the next frame is painted.
    await new Promise<void>((done) => {
      const check = () => {
        const box = document.querySelector("[data-formula-bar] output")?.textContent;
        if (box === "A1:AX200") requestAnimationFrame(() => done());
        else requestAnimationFrame(check);
      };
      check();
    });
    return performance.now() - started;
  });
  console.log(`Sheets paste 10,000 cells: ${Math.round(elapsed)} ms`);
  expect(elapsed).toBeLessThan(1000);

  await expect(grid.locator('[data-cell="199:49"]')).toHaveText("9999.25");
  await grid.focus();
  await page.keyboard.press("Control+Home");
  await expect(grid.locator('[data-cell="0:0"]')).toHaveText("Opening");
  await expect(grid.locator('[data-cell="1:1"]')).toHaveText("51.25");
  await expect.poll(() => server.patches.length, { timeout: 5000 }).toBe(1);
  expect(server.patches[0]!.changes).toHaveLength(10_000);

  // One undo step takes the whole paste back.
  await grid.focus();
  await page.keyboard.press("ControlOrMeta+z");
  await expect(grid.locator('[data-cell="0:0"]')).toHaveText("Account");
  await expect(grid.locator('[data-cell="1:1"]')).toHaveText("1000");
  await expectAccessible(page);
});
