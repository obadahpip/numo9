import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-07-T14 — stock take at 375 px (EXTRA X3 mobile stock-take) on a mocked API: a blind count
 * shows no system quantities; typing / scanning a code adds one to its line; the −/+ steppers are
 * at least 44 px; submit shows the variance review; the counter can't approve (segregation of
 * duties), a desktop review by another person approves and links the count adjustment. Both
 * layouts pass axe.
 */
const ORG = "acme";
const ID = "44444444-4444-4444-8444-444444444444";
const API = `**/api/v1/o/${ORG}/inventory/stock-takes/${ID}`;
const MAIN = { id: "main", code: "MAIN", name: "Main Warehouse" };
const line = (over: Record<string, unknown>) => ({
  id: "l1",
  position: 0,
  item: {
    id: "i1",
    code: "CH-100",
    name: "Oak dining chair",
    sku: null,
    base_unit: "ea",
    barcode: "0628233456789",
    tracking_mode: "none",
  },
  batch: null,
  serial: null,
  snapshot_qty: null,
  counted_qty: null,
  counted_by: null,
  counted_at: null,
  moved_qty: null,
  expected_qty: null,
  variance: null,
  ...over,
});
const COUNTING = {
  id: ID,
  number: "ST-0005",
  status: "counting",
  location: MAIN,
  blind: true,
  started_at: "2026-12-01T09:02:00Z",
  submitted_at: null,
  approved_at: null,
  created_at: "2026-12-01T09:00:00Z",
  notes: "",
  version: 2,
  started_by: "Sam Reyes",
  submitted_by: null,
  approved_by: null,
  cancelled_at: null,
  adjustment: null,
  show_system: false,
  can_approve: false,
  summary: { lines: 1, counted: 0, variances: null },
  lines: [line({})],
};
const SUBMITTED = {
  ...COUNTING,
  status: "submitted",
  show_system: true,
  lines: [
    line({
      snapshot_qty: "14",
      moved_qty: "-2",
      expected_qty: "12",
      counted_qty: "11",
      variance: "-1",
    }),
  ],
};

test.describe("mobile 375 px", () => {
  test.use({ viewport: { width: 375, height: 812 } });

  test("blind count: scan adds one, large steppers, submit → review, counter can't approve", async ({
    page,
  }) => {
    await mockCsrf(page);
    let state: unknown = COUNTING;
    const posted: Record<string, unknown> = {};
    await page.route(API, (r) => r.fulfill({ json: state }));
    await page.route(`${API}/count`, (r) => {
      posted.count = r.request().postDataJSON();
      return r.fulfill({ json: COUNTING });
    });
    await page.route(`${API}/submit`, (r) => {
      state = SUBMITTED;
      return r.fulfill({ json: SUBMITTED });
    });
    await page.goto(`/o/${ORG}/inventory/stock-takes/${ID}`);
    await expect(page.getByRole("heading", { name: "ST-0005 · Main Warehouse" })).toBeVisible();
    await expect(page.getByText(/^System /)).toHaveCount(0);
    await expectAccessible(page);
    const find = page.getByLabel("Scan or type item, SKU, barcode, batch or serial");
    for (let i = 0; i < 10; i += 1) {
      await find.fill("0628233456789");
      await find.press("Enter");
    }
    const plus = page.getByRole("button", { name: "One more CH-100 Oak dining chair" });
    const box = await plus.boundingBox();
    expect(box!.height).toBeGreaterThanOrEqual(44);
    expect(box!.width).toBeGreaterThanOrEqual(44);
    await plus.click();
    await expect(page.getByLabel("Counted CH-100 Oak dining chair")).toHaveValue("11");
    await expect(page.getByLabel("Counted CH-100 Oak dining chair")).toHaveAttribute(
      "inputmode",
      "decimal",
    );
    await page.getByRole("button", { name: "Submit count" }).click();
    expect(posted.count).toEqual({ lines: [{ id: "l1", counted_qty: "11" }] });
    await expect(page.locator("[data-variance-review] [data-variance='-1']")).toBeVisible();
    await expect(page.locator("[data-sod]")).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Approve — post count adjustment" }),
    ).toBeDisabled();
    await expectAccessible(page);
  });
});

test("desktop: another person approves the variances", async ({ page }) => {
  await mockCsrf(page);
  const review = { ...SUBMITTED, can_approve: true };
  await page.route(API, (r) => r.fulfill({ json: review }));
  await page.route(`${API}/approve`, (r) =>
    r.fulfill({
      json: { ...review, status: "approved", adjustment: { id: "adj1", number: "ADJ-0012" } },
    }),
  );
  await page.goto(`/o/${ORG}/inventory/stock-takes/${ID}`);
  await page.getByRole("button", { name: "Approve — post count adjustment" }).click();
  await expect(page.getByRole("link", { name: "Count adjustment ADJ-0012" })).toBeVisible();
  await expectAccessible(page);
});
