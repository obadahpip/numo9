import { expect, test, type Page } from "@playwright/test";

import { ORG, captureItem, captureList, captureRow, itemId } from "../src/capture/fixtures";
import { expectAccessible } from "./auth-helpers";
import { CAPTURE_API, mockCaptureBasics } from "./capture-fixtures";

/**
 * E-05-T17 — batch mode: next / previous, bulk confirm of high-confidence items.
 * Acceptance: 20 receipts processed without the mouse — 14 all-High receipts confirmed in bulk
 * (Shift+A, Shift+Enter), the 6 others opened (Enter) and confirmed (Enter) one after the other;
 * the inbox ends empty with the forwarding address. No click anywhere.
 */
const ALL = Array.from({ length: 20 }, (_, i) => i + 1);
const NEEDS_REVIEW = new Set([3, 7, 9, 12, 16, 20]);

async function mockInbox(page: Page) {
  const pending = new Set(ALL);
  const calls = { bulk: [] as string[][], confirms: [] as string[] };
  await mockCaptureBasics(page);
  const rowOf = (n: number) =>
    NEEDS_REVIEW.has(n)
      ? captureRow(n, {
          band: "medium",
          min_confidence: "0.700",
          counts: { high: 10, medium: 1, low: 0 },
          all_high: false,
        })
      : captureRow(n);
  await page.route(`${CAPTURE_API}?tab=*`, (r) => {
    const rows = ALL.filter((n) => pending.has(n)).map(rowOf);
    return r.fulfill({
      json: captureList(rows, {
        counts: {
          review: rows.length,
          failed: 0,
          reading: 0,
          confirmed: 20 - rows.length,
          dismissed: 0,
        },
      }),
    });
  });
  await page.route(`${CAPTURE_API}/bulk-confirm`, (r) => {
    const ids = (r.request().postDataJSON() as { ids: string[] }).ids;
    calls.bulk.push(ids);
    const confirmed = ids.filter((id) => {
      const n = ALL.find((k) => itemId(k) === id) ?? 0;
      if (NEEDS_REVIEW.has(n)) return false;
      pending.delete(n);
      return true;
    });
    return r.fulfill({
      json: {
        confirmed: confirmed.map((id) => ({ id, created: null })),
        skipped: ids
          .filter((id) => !confirmed.includes(id))
          .map((id) => ({ id, code: "capture.bulk.not_high" })),
      },
    });
  });
  for (const n of ALL) {
    await page.route(`${CAPTURE_API}/${itemId(n)}`, (r) => {
      const queue = ALL.filter((k) => pending.has(k));
      const at = queue.indexOf(n);
      return r.fulfill({
        json: captureItem(
          n,
          {
            queue: {
              position: at + 1,
              total: queue.length,
              previous: at > 0 ? itemId(queue[at - 1] ?? 0) : null,
              next: at + 1 < queue.length ? itemId(queue[at + 1] ?? 0) : null,
            },
          },
          { invoice_number: "0.700" },
        ),
      });
    });
    await page.route(`${CAPTURE_API}/${itemId(n)}/confirm`, (r) => {
      calls.confirms.push(itemId(n));
      pending.delete(n);
      return r.fulfill({
        status: 201,
        json: {
          item: captureItem(n, { review_status: "confirmed" }),
          created: { kind: "bill", id: `b${n}`, url: `/o/${ORG}/purchases/bills/b${n}` },
        },
      });
    });
  }
  return { pending, calls };
}

test("20 receipts processed without the mouse (T17)", async ({ page }) => {
  const { pending, calls } = await mockInbox(page);
  await page.goto(`/o/${ORG}/purchases/capture`);
  await expect(page.getByTestId("capture-list").locator("tbody tr")).toHaveCount(20);
  await expect(page.getByRole("button", { name: /To review \(20\)/ })).toBeVisible();

  // J / K move the current row
  const current = page.locator("tr[data-current]");
  await expect(current).toHaveAttribute("data-item", itemId(1));
  await page.keyboard.press("j");
  await page.keyboard.press("j");
  await expect(current).toHaveAttribute("data-item", itemId(3));
  await page.keyboard.press("k");
  await expect(current).toHaveAttribute("data-item", itemId(2));
  // X toggles the current row
  await page.keyboard.press("x");
  await expect(page.getByRole("checkbox", { name: "Select receipt-02.pdf" })).toBeChecked();
  await page.keyboard.press("x");
  await expect(page.getByRole("checkbox", { name: "Select receipt-02.pdf" })).not.toBeChecked();

  // bulk: every all-High item, then confirm
  await page.keyboard.press("Shift+A");
  await expect(
    page.getByRole("button", { name: "Confirm 14 high-confidence items" }),
  ).toBeEnabled();
  await page.keyboard.press("Shift+Enter");
  await expect(page.getByTestId("bulk-result")).toHaveText(
    "14 draft bills created — nothing posted.",
  );
  expect(calls.bulk).toHaveLength(1);
  expect(calls.bulk[0]).toHaveLength(14);
  await expect(page.getByTestId("capture-list").locator("tbody tr")).toHaveCount(6);

  // the 6 others: Enter opens the first, Enter confirms each and opens the next
  await expect(current).toHaveAttribute("data-item", itemId(3));
  await page.keyboard.press("Enter");
  for (const n of [3, 7, 9, 12, 16, 20]) {
    await expect(page).toHaveURL(new RegExp(`/purchases/capture/${itemId(n)}$`));
    await expect
      .poll(() => page.evaluate(() => document.activeElement?.getAttribute("name")))
      .toBe("invoice_number");
    await page.keyboard.press("Enter");
  }
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/purchases/capture$`));
  expect(calls.confirms).toHaveLength(6);
  expect(pending.size).toBe(0);
  await expect(page.getByRole("heading", { name: "Nothing to review" })).toBeVisible();
  await expect(page.getByTestId("capture-address")).toHaveText("docs+k7m2p9q4x3vb@in.numo9.ca");
  await expectAccessible(page);
});

test("empty inbox: the forwarding address with a Copy button (T17)", async ({ page }) => {
  await mockCaptureBasics(page);
  await page.route(`${CAPTURE_API}?tab=*`, (r) => r.fulfill({ json: captureList([]) }));
  await page.goto(`/o/${ORG}/purchases/capture`);
  await expect(page.getByRole("heading", { name: "Nothing to review" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Copy" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Upload in the documents inbox" })).toHaveAttribute(
    "href",
    `/o/${ORG}/documents`,
  );
  await expectAccessible(page);
});
