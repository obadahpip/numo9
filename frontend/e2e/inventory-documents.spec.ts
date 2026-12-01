import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-04-T15 adjustment and transfer editors on a mocked API: reason picker with accounts,
 * location pickers, lines on the document grid (item picker, signed quantity, unit), Save draft
 * and Post, the server's refusals shown as sent (insufficient stock 409, locked date 423), a
 * posted document read-only with its journal and Reverse (reason required). Rules are tested on
 * the real API in backend/tests/test_inventory_documents_api.py.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory`;
const ADJ = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const TRF = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const LOCATIONS = [
  {
    id: "main",
    code: "MAIN",
    name: "Main Warehouse",
    path: "Main Warehouse",
    is_default: true,
    status: "active",
    parent: null,
    depth: 1,
    on_hand: "0",
    items_in_stock: 0,
  },
  {
    id: "mtl",
    code: "MTL",
    name: "Montréal Store",
    path: "Montréal Store",
    is_default: false,
    status: "active",
    parent: null,
    depth: 1,
    on_hand: "0",
    items_in_stock: 0,
  },
];
const REASONS = [
  {
    id: "r-count",
    code: "count",
    label: "Stock count",
    is_system: true,
    account: { id: "a1", code: "5040", name: "Inventory adjustments" },
  },
  {
    id: "r-damage",
    code: "damage",
    label: "Damage",
    is_system: true,
    account: { id: "a1", code: "5040", name: "Inventory adjustments" },
  },
];
const ITEM = {
  id: "item-chair",
  code: "CH-100",
  name: "Oak dining chair",
  type: "tracked",
  sku: null,
  barcode: null,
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

function doc(kind: "adjustment" | "transfer", over: Record<string, unknown> = {}) {
  return {
    id: kind === "adjustment" ? ADJ : TRF,
    kind,
    number: "",
    status: "draft",
    date: "2026-11-30",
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
    lines: [
      {
        id: "l1",
        position: 0,
        item: { id: ITEM.id, code: ITEM.code, name: ITEM.name, sku: null, base_unit: "ea" },
        unit: { id: "u-ea", code: "ea" },
        quantity: kind === "adjustment" ? "-2" : "6",
        base_qty: kind === "adjustment" ? "-2" : "6",
        unit_cost: null,
        description: "",
        on_hand: "46",
      },
    ],
    ...(kind === "adjustment"
      ? {
          location: LOCATIONS[0],
          reason: REASONS[1],
          journal: null,
          reversal_journal: null,
          value: "0.00",
        }
      : { from_location: LOCATIONS[0], to_location: LOCATIONS[1] }),
    ...over,
  };
}

async function mockBasics(page: Page) {
  await mockCsrf(page);
  await page.route(`${API}/items?*`, (r) =>
    r.fulfill({ json: { results: [ITEM], count: 1, next_offset: null } }),
  );
  await page.route(`${API}/units`, (r) => r.fulfill({ json: { results: UNITS, counts: {} } }));
  await page.route(`${API}/locations*`, (r) =>
    r.fulfill({ json: { results: LOCATIONS, counts: { active: 2, archived: 0 } } }),
  );
  await page.route(`${API}/adjustment-reasons`, (r) => r.fulfill({ json: { results: REASONS } }));
}

test("adjustment: pick reason and item, save draft, post refused then posted, reverse", async ({
  page,
}) => {
  await mockBasics(page);
  const sent: { url: string; body: unknown }[] = [];
  let postCalls = 0;
  let current = doc("adjustment");
  await page.route(`${API}/adjustments`, async (r) => {
    sent.push({ url: r.request().url(), body: r.request().postDataJSON() });
    return r.fulfill({ status: 201, json: current });
  });
  await page.route(`${API}/adjustments/${ADJ}`, async (r) => {
    if (r.request().method() === "PATCH")
      sent.push({ url: r.request().url(), body: r.request().postDataJSON() });
    return r.fulfill({ json: current });
  });
  await page.route(`${API}/adjustments/${ADJ}/post`, async (r) => {
    postCalls += 1;
    if (postCalls === 1)
      return r.fulfill({
        status: 409,
        json: {
          code: "inventory.stock.insufficient",
          detail:
            "Only 1 units of SKU CH-100 are in Main Warehouse. Reduce the quantity to 1, choose another location, or turn on back-ordering for this item.",
        },
      });
    if (postCalls === 2)
      return r.fulfill({
        status: 423,
        json: {
          code: "lock.violation",
          detail: "The books are locked up to 30 Nov 2026 for everyone.",
        },
      });
    current = doc("adjustment", {
      number: "ADJ-0012",
      status: "posted",
      posted_by: "Dana Lee",
      journal: { id: "j1", number: "JE-001048", url: `/o/${ORG}/accounting/journals/j1` },
      value: "-115.90",
    });
    return r.fulfill({ json: current });
  });
  await page.route(`${API}/adjustments/${ADJ}/reverse`, async (r) => {
    sent.push({ url: r.request().url(), body: r.request().postDataJSON() });
    current = doc("adjustment", {
      number: "ADJ-0012",
      status: "reversed",
      reversal_reason: "Counted again",
      reversal_date: "2026-11-30",
    });
    return r.fulfill({ json: current });
  });

  await page.goto(`/o/${ORG}/inventory/adjustments/new`);
  const editor = page.locator("[data-stock-document]");
  await expect(page.getByRole("heading", { name: "New stock adjustment", level: 1 })).toBeVisible();
  await page
    .getByLabel("Reason")
    .selectOption({ label: "Damage — posts to 5040 Inventory adjustments" });
  await expect(page.getByLabel("Location")).toHaveValue("main");
  await page.getByRole("combobox", { name: "Item, line 1" }).fill("CH-100");
  await page.getByRole("option", { name: /CH-100 Oak dining chair/ }).click();
  await page.getByRole("textbox", { name: "Qty (+ / −), line 1" }).fill("-2");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(editor.locator("[data-document-notice]")).toHaveText("Draft saved.");
  expect(sent[0]?.body).toMatchObject({
    reason: "r-damage",
    location: "main",
    lines: [{ item: "item-chair", quantity: "-2" }],
  });

  await page.getByRole("button", { name: "Post" }).click();
  await expect(editor.locator("[data-document-problem]")).toContainText(
    "Only 1 units of SKU CH-100 are in Main Warehouse",
  );
  await page.getByRole("button", { name: "Post" }).click();
  await expect(editor.locator("[data-document-problem]")).toHaveText(
    "The books are locked up to 30 Nov 2026 for everyone.",
  );
  await page.getByRole("button", { name: "Post" }).click();
  await expect(editor.locator("[data-document-notice]")).toHaveText("ADJ-0012 posted.");
  await expect(page.getByRole("heading", { name: "Adjustment ADJ-0012" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Journal JE-001048" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save draft" })).toHaveCount(0);

  await page.getByRole("button", { name: "Reverse" }).click();
  const dialog = page.getByRole("dialog", { name: "Reverse ADJ-0012?" });
  await expect(dialog.getByRole("button", { name: "Reverse" })).toBeDisabled();
  await dialog.getByLabel("Reason (required)").fill("Counted again");
  await dialog.getByRole("button", { name: "Reverse" }).click();
  await expect(editor.locator("[data-document-notice]")).toHaveText("ADJ-0012 reversed.");
  expect(sent.at(-1)?.body).toEqual({ reason: "Counted again" });
});

test("transfer: from / to pickers, post, view movements link", async ({ page }) => {
  await mockBasics(page);
  let current = doc("transfer");
  const sent: unknown[] = [];
  await page.route(`${API}/transfers`, async (r) => {
    sent.push(r.request().postDataJSON());
    return r.fulfill({ status: 201, json: current });
  });
  await page.route(`${API}/transfers/${TRF}`, (r) => r.fulfill({ json: current }));
  await page.route(`${API}/transfers/${TRF}/post`, (r) => {
    current = doc("transfer", { number: "TRF-0007", status: "posted", posted_by: "Dana Lee" });
    return r.fulfill({ json: current });
  });
  await page.goto(`/o/${ORG}/inventory/transfers/new`);
  await page
    .getByRole("combobox", { name: "To", exact: true })
    .selectOption({ label: "Montréal Store" });
  await page.getByRole("combobox", { name: "Item, line 1" }).fill("chair");
  await page.getByRole("option", { name: /CH-100/ }).click();
  await page.getByRole("textbox", { name: "Qty, line 1" }).fill("6");
  await page.getByRole("button", { name: "Post" }).click();
  await expect(page.getByRole("heading", { name: "Transfer TRF-0007" })).toBeVisible();
  expect(sent[0]).toMatchObject({
    from_location: "main",
    to_location: "mtl",
    lines: [{ quantity: "6" }],
  });
  await expect(page.getByRole("link", { name: "View movements" })).toHaveAttribute(
    "href",
    `/o/${ORG}/inventory/movements?source_type=inventory.transfer&source_id=${TRF}`,
  );
  await expectAccessible(page);
});
