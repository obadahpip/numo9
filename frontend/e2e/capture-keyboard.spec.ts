import { expect, test, type Page } from "@playwright/test";

import { ORG, captureItem, itemId } from "../src/capture/fixtures";
import { expectAccessible } from "./auth-helpers";
import { CAPTURE_API, mockCaptureBasics } from "./capture-fixtures";

/**
 * E-05-T16 — confidence dots, low-confidence-first tab order and keyboard shortcuts.
 * Acceptance: the tab order starts at the lowest confidence — the item opens with the Low
 * invoice number focused, Tab then visits the Medium fields (tax 0.74, account 0.80) before the
 * High ones. Also: a dot and a word on every field, Enter confirms (and opens the next item), Esc
 * leaves a field, J / K move between items.
 */
async function mockItems(page: Page, posted: unknown[]) {
  await mockCaptureBasics(page);
  for (const n of [1, 2, 3]) {
    const item = captureItem(n, {
      queue: {
        position: n,
        total: 3,
        previous: n > 1 ? itemId(n - 1) : null,
        next: n < 3 ? itemId(n + 1) : null,
      },
    });
    await page.route(`${CAPTURE_API}/${itemId(n)}`, (r) => r.fulfill({ json: item }));
    await page.route(`${CAPTURE_API}/${itemId(n)}/confirm`, (r) => {
      posted.push(r.request().postDataJSON());
      return r.fulfill({
        status: 201,
        json: {
          item: { ...item, review_status: "confirmed" },
          created: { kind: "bill", id: "b1", url: `/o/${ORG}/purchases/bills/b1` },
        },
      });
    });
  }
}

const focusedField = (page: Page) =>
  page.evaluate(() => document.activeElement?.getAttribute("name") ?? "");

test("tab order starts at the lowest confidence; dots and words on every field (T16)", async ({
  page,
}) => {
  await mockItems(page, []);
  await page.goto(`/o/${ORG}/purchases/capture/${itemId(1)}`);
  await expect(page.locator('[data-field="invoice_number"] [data-confidence="low"]')).toHaveText(
    "Low",
  );
  await expect(page.locator('[data-field="hst"] [data-confidence="medium"]')).toHaveText("Medium");
  await expect(page.locator('[data-field="total"] [data-confidence="high"]')).toHaveText("High");
  await expect(page.locator('[data-field="gst"]')).toHaveCount(0); // nothing read, not shown
  const fields = page.locator("[data-field]");
  const count = await fields.count();
  for (let i = 0; i < count; i += 1) {
    await expect(fields.nth(i).locator("[data-confidence]")).toHaveCount(1);
  }

  await expect.poll(() => focusedField(page)).toBe("invoice_number");
  await expect(page.getByTestId("region-highlight")).toHaveAttribute(
    "aria-label",
    "Where Supplier invoice no. was read",
  );
  const order: string[] = [];
  for (let i = 0; i < 4; i += 1) {
    await page.keyboard.press("Tab");
    order.push(await focusedField(page));
  }
  expect(order).toEqual(["hst", "account", "currency", "date"]);
  await expectAccessible(page);
});

test("Enter confirms and opens the next item; Esc then J / K move between items (T16)", async ({
  page,
}) => {
  const posted: Record<string, unknown>[] = [];
  await mockItems(page, posted);
  await page.goto(`/o/${ORG}/purchases/capture/${itemId(1)}`);
  await expect.poll(() => focusedField(page)).toBe("invoice_number");
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("4821");
  await page.keyboard.press("Enter");
  await expect.poll(() => posted.length).toBe(1);
  expect(posted[0]).toMatchObject({
    kind: "bill",
    invoice_number: "4821",
    supplier: captureItem(1).supplier?.id,
    date: "2026-11-14",
    total: "56.50",
    hst: "6.50",
  });
  await expect(page).toHaveURL(new RegExp(`/purchases/capture/${itemId(2)}$`));
  await expect(page.getByTestId("queue-counter")).toHaveText("2 of 3 to review");

  // J while typing types a J; after Esc it moves
  await expect.poll(() => focusedField(page)).toBe("invoice_number");
  await page.keyboard.press("Escape");
  await page.keyboard.press("j");
  await expect(page).toHaveURL(new RegExp(`/purchases/capture/${itemId(3)}$`));
  await expect.poll(() => focusedField(page)).toBe("invoice_number");
  await page.keyboard.press("Escape");
  await page.keyboard.press("k");
  await expect(page).toHaveURL(new RegExp(`/purchases/capture/${itemId(2)}$`));
});

test("a used invoice number is blocked with a link to the bill (T16 / T10)", async ({ page }) => {
  await mockCaptureBasics(page);
  await page.route(`${CAPTURE_API}/${itemId(1)}`, (r) => r.fulfill({ json: captureItem(1) }));
  await page.route(`${CAPTURE_API}/${itemId(1)}/confirm`, (r) =>
    r.fulfill({
      status: 409,
      json: {
        code: "capture.duplicate.number",
        detail: "Invoice 48Z1 from Staples Canada ULC is already on BILL-0042 (12 Nov 2026).",
        existing: {
          id: "b42",
          number: "BILL-0042",
          supplier_invoice_no: "48Z1",
          date: "2026-11-12",
          total: "56.50",
          status: "draft",
          url: `/o/${ORG}/purchases/bills/b42`,
        },
        suspects: [],
      },
    }),
  );
  await page.goto(`/o/${ORG}/purchases/capture/${itemId(1)}`);
  await expect.poll(() => focusedField(page)).toBe("invoice_number");
  await page.keyboard.press("Enter");
  const alert = page.getByRole("alert").filter({ hasText: "Duplicate" });
  await expect(alert).toContainText("Duplicate — not created");
  await expect(alert.getByRole("link", { name: "Open BILL-0042" })).toHaveAttribute(
    "href",
    `/o/${ORG}/purchases/bills/b42`,
  );
});
