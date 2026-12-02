import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-06-T11 batch / serial picker in the stock line grid on a mocked API: Ctrl+B opens it from a
 * line of a serial item, 100 serial numbers pasted at once (acceptance), the range generator,
 * the count against the quantity in the cell, the serials sent with the draft; a transfer of a
 * batch item takes the first-expiry-first-out suggestion. Rules are tested on the real API in
 * backend/tests/test_inventory_tracking_movements.py and test_inventory_tracking_api.py.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory`;
const ADJ = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const TRF = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const LOCATIONS = [
  { id: "main", code: "MAIN", name: "Main Warehouse", path: "Main Warehouse", is_default: true },
  { id: "mtl", code: "MTL", name: "Montréal Store", path: "Montréal Store", is_default: false },
].map((l) => ({ ...l, status: "active", parent: null, depth: 1, on_hand: "0", items_in_stock: 0 }));
const REASONS = [
  {
    id: "r-opening",
    code: "opening",
    label: "Opening stock",
    is_system: true,
    account: { id: "a2", code: "3900", name: "Conversion balances suspense" },
  },
];
const SAW = {
  id: "item-saw",
  code: "SAW-9",
  name: "Mitre saw",
  type: "tracked",
  sku: null,
  barcode: null,
  tracking_mode: "serial",
};
const STAIN = {
  ...SAW,
  id: "item-stain",
  code: "PT-500",
  name: "Wood stain",
  tracking_mode: "batch",
};
const UNITS = [
  {
    id: "u-ea",
    code: "ea",
    name: "Each",
    name_i18n: {},
    dimension: "count",
    is_system: true,
    position: 0,
    aliases: [],
    in_use: null,
    conversions: [],
  },
];
const SERIALS = Array.from({ length: 100 }, (_, i) => `SN-${String(i + 1).padStart(3, "0")}`);

function doc(kind: "adjustment" | "transfer", body: Record<string, unknown>) {
  const lines = (body.lines as Record<string, unknown>[] | undefined) ?? [];
  const item = kind === "adjustment" ? SAW : STAIN;
  return {
    id: kind === "adjustment" ? ADJ : TRF,
    kind,
    number: "",
    status: "draft",
    date: "2026-12-02",
    reference: "",
    notes: "",
    version: 1,
    posted_at: null,
    posted_by: null,
    reversed_at: null,
    reversed_by: null,
    reversal_reason: "",
    reversal_date: null,
    movements_url: "movements",
    lines: lines.map((line, i) => ({
      id: `l${i + 1}`,
      position: i,
      item: {
        id: item.id,
        code: item.code,
        name: item.name,
        sku: null,
        base_unit: "ea",
        tracking_mode: item.tracking_mode,
      },
      unit: null,
      quantity: line.quantity,
      base_qty: line.quantity,
      unit_cost: line.unit_cost ?? null,
      description: "",
      on_hand: "0",
      tracking: line.tracking ?? {},
    })),
    ...(kind === "adjustment"
      ? {
          location: LOCATIONS[0],
          reason: REASONS[0],
          journal: null,
          reversal_journal: null,
          value: "0.00",
        }
      : { from_location: LOCATIONS[0], to_location: LOCATIONS[1] }),
  };
}

async function mockBasics(page: Page) {
  await mockCsrf(page);
  await page.route(`${API}/items?*`, (r) =>
    r.fulfill({ json: { results: [SAW, STAIN], count: 2, next_offset: null } }),
  );
  await page.route(`${API}/units`, (r) => r.fulfill({ json: { results: UNITS, counts: {} } }));
  await page.route(`${API}/locations*`, (r) =>
    r.fulfill({ json: { results: LOCATIONS, counts: { active: 2, archived: 0 } } }),
  );
  await page.route(`${API}/adjustment-reasons`, (r) => r.fulfill({ json: { results: REASONS } }));
}

test("adjustment: Ctrl+B opens the serial picker, 100 serials pasted, range generator, saved", async ({
  page,
}) => {
  await mockBasics(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/adjustments`, async (r) => {
    const body = r.request().postDataJSON() as Record<string, unknown>;
    sent.push(body);
    return r.fulfill({ status: 201, json: doc("adjustment", body) });
  });
  await page.goto(`/o/${ORG}/inventory/adjustments/new`);
  await page.getByLabel("Reason").selectOption({ index: 1 });
  await page.getByRole("combobox", { name: "Item, line 1" }).fill("SAW-9");
  await page.getByRole("option", { name: /SAW-9 Mitre saw/ }).click();
  const qty = page.getByRole("textbox", { name: "Qty (+ / −), line 1" });
  await qty.fill("100");
  await expect(page.locator("[data-tracking-cell]").first()).toHaveText("Pick serials (0 of 100)");

  await qty.focus();
  await page.keyboard.press("Control+b");
  const dialog = page.getByRole("dialog", { name: "Serial numbers — SAW-9 Mitre saw" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel(/Paste many/).fill(SERIALS.join("\n"));
  await dialog.getByRole("button", { name: "Add", exact: true }).click();
  await expect(dialog.locator("[data-serial-count]")).toHaveText("100 of 100");
  await expect(dialog.locator("[data-serial-chips] li")).toHaveCount(100);
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Done" }).click();
  await expect(page.locator("[data-tracking-cell]").first()).toHaveText("100 serials");
  await expect(page.locator("[data-tracking-cell]").first()).toHaveAttribute(
    "data-tracking-cell",
    "complete",
  );

  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator("[data-document-notice]")).toHaveText("Draft saved.");
  const line = (sent[0]?.lines as { tracking: { serials: string[] } }[])[0]!;
  expect(line.tracking.serials).toHaveLength(100);
  expect([line.tracking.serials[0], line.tracking.serials[99]]).toEqual(["SN-001", "SN-100"]);

  // The range generator: clear and regenerate SN-001 … SN-100.
  await page.locator("[data-tracking-cell]").first().click();
  const again = page.getByRole("dialog", { name: "Serial numbers — SAW-9 Mitre saw" });
  await again.getByRole("button", { name: "Clear all" }).click();
  await again.getByLabel("To", { exact: true }).fill("100");
  await again.getByRole("button", { name: "Add range" }).click();
  await expect(again.locator("[data-serial-count]")).toHaveText("100 of 100");
  await expect(again.getByText("SN-100", { exact: true })).toBeVisible();
});

test("transfer: batch picker takes the first-expiry-first-out suggestion", async ({ page }) => {
  await mockBasics(page);
  const sent: Record<string, unknown>[] = [];
  await page.route(`${API}/batches/suggest?*`, (r) =>
    r.fulfill({
      json: {
        item: STAIN.id,
        location: LOCATIONS[0],
        qty: "30",
        date: "2026-12-02",
        rows: [
          {
            batch: { id: "b1", number: "L-2311", mfg_date: null, expiry_date: "2026-12-20" },
            available: "20",
            take: "20",
            expiry_state: "soon",
          },
          {
            batch: { id: "b2", number: "L-2402", mfg_date: null, expiry_date: "2027-03-01" },
            available: "70",
            take: "10",
            expiry_state: "ok",
          },
        ],
        expired: [
          {
            batch: { id: "b0", number: "L-2310", mfg_date: null, expiry_date: "2026-11-30" },
            available: "6",
            take: "0",
            expiry_state: "expired",
          },
        ],
        shortfall: "0",
        expired_policy: "warn",
      },
    }),
  );
  await page.route(`${API}/transfers`, async (r) => {
    const body = r.request().postDataJSON() as Record<string, unknown>;
    sent.push(body);
    return r.fulfill({ status: 201, json: doc("transfer", body) });
  });
  await page.goto(`/o/${ORG}/inventory/transfers/new`);
  await page
    .getByRole("combobox", { name: "To", exact: true })
    .selectOption({ label: "Montréal Store" });
  await page.getByRole("combobox", { name: "Item, line 1" }).fill("PT-500");
  await page.getByRole("option", { name: /PT-500 Wood stain/ }).click();
  const qty = page.getByRole("textbox", { name: "Qty, line 1" });
  await qty.fill("30");
  await qty.focus();
  await page.keyboard.press("Control+b");
  const dialog = page.getByRole("dialog", { name: "Batches — PT-500 Wood stain" });
  await dialog.getByRole("button", { name: "Suggest (first expiry first)" }).click();
  await expect(dialog.locator("[data-batch-count]")).toHaveText("30 of 30");
  await expect(dialog.getByText("Expired, skipped by the suggestion: L-2310")).toBeVisible();
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Done" }).click();
  await expect(page.locator("[data-tracking-cell]").first()).toHaveText("2 batches");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.locator("[data-document-notice]")).toHaveText("Draft saved.");
  expect((sent[0]?.lines as { tracking: unknown }[])[0]!.tracking).toEqual({
    batches: [
      { number: "L-2311", qty: "20" },
      { number: "L-2402", qty: "10" },
    ],
  });
});
