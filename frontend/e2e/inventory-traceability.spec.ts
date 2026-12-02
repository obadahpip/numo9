import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-06-T12 traceability report and the item's Batches/Serials tab on a mocked API: search a
 * batch, its receipts and supplier backward, its documents, customers (recall list) and transfer
 * forward; the tab lists batch × location with expiry chips (amber ≤ 30 days, red expired) and
 * opens the trace; both pages pass axe.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory`;
const ITEM = "11111111-1111-4111-8111-111111111111";
const BATCH_ID = "22222222-2222-4222-8222-222222222222";
const MAIN = { id: "main", code: "MAIN", name: "Main Warehouse" };
const MTL = { id: "mtl", code: "MTL", name: "Montréal Store" };
const STAIN = {
  id: ITEM,
  code: "PT-500",
  name: "Wood stain",
  sku: null,
  base_unit: "ea",
  tracking_mode: "batch",
};
const soon = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
const BATCH = {
  id: BATCH_ID,
  number: "L-2311",
  item: STAIN,
  mfg_date: "2026-06-20",
  expiry_date: soon(18),
  expiry_state: "soon",
  on_hand: "20",
  levels: [
    { location: MAIN, qty: "14" },
    { location: MTL, qty: "6" },
  ],
};
const EXPIRED = {
  ...BATCH,
  id: "33333333-3333-4333-8333-333333333333",
  number: "L-2310",
  expiry_date: soon(-2),
  expiry_state: "expired",
  on_hand: "6",
  levels: [{ location: MAIN, qty: "6" }],
};
const row = (over: Record<string, unknown>) => ({
  movement: "m1",
  date: "2026-07-02",
  type: "receipt",
  qty: "60",
  location: MAIN,
  to_location: null,
  source: {
    type: "purchases.goods_receipt",
    id: "g1",
    label: "Receipt PO-0031",
    url: `/o/${ORG}/purchases/orders/p1`,
  },
  contact: { id: "s1", name: "Prairie Coatings Ltd." },
  is_reversal: false,
  reversed: false,
  direction: "backward",
  ...over,
});
const TRACE = {
  kind: "batch",
  batch: BATCH,
  received: "60",
  chain: [],
  backward: [row({})],
  forward: [
    row({
      movement: "m2",
      date: "2026-08-14",
      type: "issue",
      qty: "-24",
      direction: "forward",
      source: {
        type: "sales.invoice_revision",
        id: "r1",
        label: "Invoice INV-0118",
        url: `/o/${ORG}/sales/invoices/i1`,
      },
      contact: { id: "c1", name: "Cedar Homes Inc." },
    }),
    row({
      movement: "m3",
      date: "2026-09-03",
      type: "transfer_out",
      qty: "6",
      to_location: MTL,
      direction: "forward",
      source: {
        type: "inventory.transfer",
        id: "t1",
        label: "TRF-0007",
        url: `/o/${ORG}/inventory/transfers/t1`,
      },
      contact: null,
    }),
  ],
  suppliers: [{ id: "s1", name: "Prairie Coatings Ltd.", qty: "60" }],
  customers: [{ id: "c1", name: "Cedar Homes Inc.", qty: "24" }],
};

test("traceability: search a batch, backward and forward with the recall list", async ({
  page,
}) => {
  await mockCsrf(page);
  await page.route(`${API}/batches?*`, (r) => r.fulfill({ json: { count: 1, results: [BATCH] } }));
  await page.route(`${API}/batches/${BATCH_ID}/trace`, (r) => r.fulfill({ json: TRACE }));
  await page.goto(`/o/${ORG}/inventory/trace`);
  await expect(page.getByRole("heading", { name: "Traceability", level: 1 })).toBeVisible();
  await page.getByLabel("Number or item code").fill("L-2311");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Batch L-2311 — PT-500 Wood stain" }),
  ).toBeVisible();
  await expect(page.locator("[data-expiry]").first()).toHaveAttribute("data-expiry", "soon");
  const back = page.locator("[data-trace-backward]");
  await expect(back.getByRole("link", { name: "Receipt PO-0031" })).toBeVisible();
  await expect(back.getByText("Prairie Coatings Ltd.: 60")).toBeVisible();
  const forward = page.locator("[data-trace-forward]");
  await expect(forward.getByRole("link", { name: "Invoice INV-0118" })).toBeVisible();
  await expect(forward.getByText("Main Warehouse → Montréal Store")).toBeVisible();
  await expect(forward.locator("[data-trace-totals=customers]")).toContainText(
    "Cedar Homes Inc.: 24",
  );
  await expectAccessible(page);
});

test("item Batches/Serials tab: batches per location with expiry chips, open the trace", async ({
  page,
}) => {
  await mockCsrf(page);
  await page.route(`${API}/items/${ITEM}`, (r) =>
    r.fulfill({ json: { ...STAIN, type: "tracked", status: "active", tracking_locked: null } }),
  );
  await page.route(`${API}/batches?*`, (r) =>
    r.fulfill({ json: { count: 2, results: [BATCH, EXPIRED] } }),
  );
  await page.route(`${API}/batches/${BATCH_ID}/trace`, (r) => r.fulfill({ json: TRACE }));
  await page.goto(`/o/${ORG}/inventory/items/${ITEM}/tracking`);
  await expect(page.getByRole("link", { name: "Batches/Serials" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  const table = page.locator("[data-batch-table]");
  await expect(table.locator("tbody tr")).toHaveCount(3);
  await expect(table.locator("[data-expiry=soon]")).toHaveCount(2);
  await expect(table.locator("[data-expiry=expired]")).toHaveText(/^Expired /);
  await expectAccessible(page);
  await table.getByRole("link", { name: "Trace L-2311" }).first().click();
  await expect(page).toHaveURL(new RegExp(`/inventory/trace\\?batch=${BATCH_ID}`));
  await expect(
    page.getByRole("heading", { name: "Batch L-2311 — PT-500 Wood stain" }),
  ).toBeVisible();
});
