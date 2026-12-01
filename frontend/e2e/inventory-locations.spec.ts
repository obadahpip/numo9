import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-03-T09 locations screen on a mocked API: the warehouse → zone → bin tree with the default
 * star and stock summaries, dragging a bin onto another location (PATCH parent), adding a
 * location, the archive guard (409 with stock: the server's message shown) and archiving the
 * default (asks for the new default first). Rules are tested on the real API in
 * backend/tests/test_inventory_stock_api.py.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}/inventory/locations`;
const HAS_STOCK =
  "Montréal Store (MTL) holds 6 units of 1 items, so it can't be archived yet. Transfer the stock to another location or adjust it to zero, then archive it.";

const loc = (
  id: string,
  code: string,
  name: string,
  over: Record<string, unknown> = {},
): Record<string, unknown> => ({
  id,
  code,
  name,
  parent: null,
  depth: 1,
  path: name,
  is_default: false,
  status: "active",
  address_line1: "",
  address_line2: "",
  city: "",
  province: "",
  postal_code: "",
  country: "CA",
  on_hand: "0",
  items_in_stock: 0,
  ...over,
});

async function mockLocations(page: Page) {
  await mockCsrf(page);
  const rows = [
    loc("main", "MAIN", "Main Warehouse", { is_default: true, on_hand: "46", items_in_stock: 3 }),
    loc("bin", "MAIN-A-01", "Bin A-01", {
      parent: "main",
      depth: 2,
      path: "Main Warehouse › Bin A-01",
      on_hand: "12",
      items_in_stock: 1,
    }),
    loc("mtl", "MTL", "Montréal Store", { on_hand: "6", items_in_stock: 1 }),
    loc("old", "OLD", "Old shed", { status: "archived" }),
  ];
  const calls: { method: string; url: string; body: unknown }[] = [];
  await page.route(`${API}?status=all`, (r) =>
    r.fulfill({ json: { results: rows, counts: { active: 3, archived: 1 } } }),
  );
  await page.route(API, async (r) => {
    const body = r.request().postDataJSON() as Record<string, unknown>;
    calls.push({ method: "POST", url: r.request().url(), body });
    const made = loc("tor", String(body.code), String(body.name));
    rows.push(made);
    return r.fulfill({ status: 201, json: made });
  });
  await page.route(`${API}/*`, async (r) => {
    const body = r.request().postDataJSON() as Record<string, unknown>;
    calls.push({ method: r.request().method(), url: r.request().url(), body });
    const row = rows.find((x) =>
      r
        .request()
        .url()
        .endsWith(`/${String(x.id)}`),
    )!;
    if (body.parent === "mtl") {
      Object.assign(row, { parent: "mtl", depth: 2, path: "Montréal Store › Bin A-01" });
    }
    return r.fulfill({ json: row });
  });
  await page.route(`${API}/*/archive`, async (r) => {
    const body = r.request().postDataJSON() as Record<string, unknown>;
    calls.push({ method: "POST", url: r.request().url(), body });
    if (r.request().url().includes("/mtl/")) {
      return r.fulfill({
        status: 409,
        json: { code: "inventory.location.has_stock", detail: HAS_STOCK },
      });
    }
    if (r.request().url().includes("/main/") && !body.new_default) {
      return r.fulfill({
        status: 409,
        json: { code: "inventory.location.default_needed", detail: "Choose the new default." },
      });
    }
    const row = rows.find((x) =>
      r
        .request()
        .url()
        .includes(`/${String(x.id)}/`),
    )!;
    row.status = "archived";
    return r.fulfill({ json: row });
  });
  return calls;
}

test("locations: tree, default star, stock summary and drag to re-parent", async ({ page }) => {
  const calls = await mockLocations(page);
  await page.goto(`/o/${ORG}/inventory/locations`);
  const screen = page.locator("[data-locations-page]");
  await expect(page.getByRole("heading", { name: "Locations", level: 1 })).toBeVisible();
  const tree = page.getByRole("tree", { name: "Location tree" });
  await expect(tree.getByRole("treeitem")).toHaveCount(3);
  const main = tree.locator('[data-location="MAIN"]');
  await expect(main.getByText("Default")).toBeVisible();
  await expect(main.getByText("46 on hand · 3 items")).toBeVisible();
  await expect(tree.locator('[data-location="MAIN-A-01"]')).toHaveAttribute("aria-level", "2");
  await expectAccessible(page);

  await page
    .getByRole("img", { name: "Move Bin A-01 (drag onto another location)" })
    .dragTo(tree.locator('[data-location="MTL"]'));
  await expect(screen.getByRole("status")).toHaveText(
    "MAIN-A-01 moved: Montréal Store › Bin A-01.",
  );
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ parent: "mtl" });

  await page.getByRole("button", { name: "Archived 1" }).click();
  await expect(tree.getByRole("treeitem")).toHaveCount(1);
  await expect(tree.getByText("Old shed")).toBeVisible();
});

test("locations: add, archive guard with stock, archiving the default", async ({ page }) => {
  const calls = await mockLocations(page);
  await page.goto(`/o/${ORG}/inventory/locations`);
  const screen = page.locator("[data-locations-page]");
  await page.getByRole("button", { name: "Add location" }).click();
  await page.getByLabel("Code", { exact: true }).fill("TOR");
  await page.getByLabel("Name", { exact: true }).fill("Toronto");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(screen.getByRole("status")).toHaveText("TOR saved.");
  expect(calls[0]?.body).toMatchObject({ code: "TOR", name: "Toronto", parent: null });

  await page.getByRole("button", { name: "Archive Montréal Store" }).click();
  await expect(screen.getByRole("alert")).toHaveText(HAS_STOCK);

  await page.getByRole("button", { name: "Archive Main Warehouse" }).click();
  const dialog = page.getByRole("dialog", {
    name: "Choose the new default before archiving Main Warehouse",
  });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("New default location").selectOption({ label: "Montréal Store" });
  await dialog.getByRole("button", { name: "Archive" }).click();
  await expect(screen.getByRole("status")).toHaveText("Main Warehouse archived.");
  expect(calls.at(-1)?.body).toEqual({ new_default: "mtl" });
});
