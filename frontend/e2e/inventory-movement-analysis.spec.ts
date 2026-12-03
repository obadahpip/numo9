import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-10-T08 — Movement & cover on a mocked API: the sortable table with traffic-light cover chips
 * (words or a number), class filter chips with counts, the window control and the stock-out
 * option re-query, ⓘ explainers, badges, selection → bulk bar with the write-down draft dialog
 * (drafts, never posted) and the markdown action disabled with its reason, the row menu, the
 * 375 px card view; axe on the page, the dialog and the cards.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const T = { dead_days: 180, slow_cover_days: 180, fast_cover_days: 30 };
const MAIN = { id: "l-main", code: "MAIN", name: "Main warehouse" };
const MTL = { id: "l-mtl", code: "MTL", name: "Montréal Store" };
const row = (code: string, name: string, over: Record<string, unknown> = {}) => ({
  item: { id: `i-${code}`, code, name },
  location: MAIN,
  on_hand: "10",
  on_hand_value: "50.00",
  back_order: false,
  sold: "12",
  velocity: "0.4000",
  sigma: "1.1626",
  days: 30,
  history_days: 30,
  stockout_days: 0,
  insufficient_history: false,
  cover_days: "25.0",
  last_sale: "2026-10-22",
  last_receipt: "2026-10-28",
  idle_days: 9,
  opening: "12",
  received: "11",
  sell_through: "52.2",
  cogs: "60.00",
  average_value: "22.50",
  turnover: "2.67",
  dio: "11.3",
  class: "fast",
  reason: "fast.cover",
  ...over,
});
const RUG = row("RUG-8", "Wool rug 8×10", {
  on_hand: "9", on_hand_value: "45.00", velocity: "0.0000", sigma: "0.0000", cover_days: null,
  last_sale: "2026-04-01", idle_days: 213, sell_through: "0.0", turnover: "0.00", dio: null,
  class: "dead", reason: "dead.idle",
}); // prettier-ignore
const ROWS = [
  RUG,
  row("TB-200", "Oak table", { on_hand: "5", on_hand_value: "25.00", velocity: "0.0000",
    cover_days: null, last_sale: null, class: "slow", reason: "slow.no_sales" }),
  row("DSK-2", "Walnut desk", { on_hand: "70", cover_days: "70.0", class: "normal", reason: "normal" }),
  row("CH-100", "Oak dining chair", { stockout_days: 5 }),
  row("LMP-30", "Brass floor lamp", { location: MTL, on_hand: "6", on_hand_value: "30.00",
    cover_days: "24.0", insufficient_history: true, history_days: 16 }),
  row("TB-200", "Oak table", { location: MTL, on_hand: "-2", on_hand_value: "0.00",
    back_order: true, cover_days: "0.0", sell_through: null, insufficient_history: true,
    history_days: 2 }),
]; // prettier-ignore
const body = (rows: unknown[], over: Record<string, unknown> = {}) => ({
  as_at: "2026-10-31",
  window: 90,
  exclude_stockouts: false,
  period: { from: "2026-08-03", to: "2026-10-31" },
  snapshot: { first_date: "2026-08-02", last_date: "2026-10-31", built_at: "2026-11-01T08:27:00Z" },
  thresholds: T,
  counts: { fast: 3, normal: 1, slow: 1, dead: 1, all: 6, insufficient_history: 2 },
  total: rows.length,
  sort: "cover",
  direction: "desc",
  limit: 50,
  offset: 0,
  markdown_available: false,
  rows,
  ...over,
});

async function mockApi(page: Page, queries: string[], posts: unknown[]): Promise<void> {
  await mockCsrf(page);
  await page.route(`${API}/inventory/locations*`, (r) =>
    r.fulfill({
      json: {
        results: [
          { ...MAIN, status: "active" },
          { ...MTL, status: "active" },
        ],
        counts: { active: 2, archived: 0 },
      },
    }),
  );
  await page.route(`${API}/inventory/analytics/movement?*`, (r) => {
    const url = new URL(r.request().url());
    queries.push(url.search);
    if (url.searchParams.get("class") === "dead")
      return r.fulfill({ json: body([RUG], { total: 1 }) });
    if (url.searchParams.get("window") === "30")
      return r.fulfill({ json: body(ROWS, { window: 30 }) });
    return r.fulfill({ json: body(ROWS) });
  });
  await page.route(`${API}/inventory/analytics/movement/write-downs`, (r) => {
    posts.push(r.request().postDataJSON());
    return r.fulfill({
      status: 201,
      json: {
        drafts: [
          { id: "adj-1", status: "draft", href: `/o/${ORG}/inventory/adjustments/adj-1`,
            location: MAIN, estimated_value: "70.00", lines: [] },
        ],
        skipped: 0,
      },
    }); // prettier-ignore
  });
}

test("movement & cover: table, chips, filters, explainers, write-down drafts", async ({ page }) => {
  const queries: string[] = [];
  const posts: unknown[] = [];
  await mockApi(page, queries, posts);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/o/${ORG}/inventory/analytics/movement`);
  await expect(page.getByRole("heading", { name: "Movement & cover", level: 1 })).toBeVisible();
  await expect(page.getByTestId("snapshot")).toContainText("Stock snapshot as of 31 Oct 2026");
  const table = page.getByTestId("movement-table");
  await expect(table.locator("tbody tr")).toHaveCount(6);
  const rug = table.locator("tr[data-row='i-RUG-8:l-main']");
  await expect(rug.locator("[data-cover]")).toHaveText("No recent sales");
  await expect(rug.locator("[data-cover]")).toHaveAttribute("data-cover", "danger");
  await expect(rug.getByLabel("Class: Dead")).toBeVisible();
  await expect(table.getByLabel("Cover 70 days")).toHaveAttribute("data-cover", "warning");
  await expect(table.getByLabel("Cover 25 days")).toHaveAttribute("data-cover", "success");
  await expect(table.locator("tr[data-row='i-LMP-30:l-mtl']")).toContainText(
    "New: 16 days of history",
  );
  await expect(table.locator("tr[data-row='i-TB-200:l-mtl']")).toContainText("Back-order");
  await expect(page.getByRole("button", { name: "All 6" })).toHaveAttribute("aria-pressed", "true");
  expect(queries[0]).toContain("sort=cover&direction=desc");
  await expectAccessible(page);

  // The window and the stock-out option re-query; the stock-out badge appears.
  await page
    .getByRole("group", { name: "Window" })
    .getByRole("button", { name: "30 days" })
    .click();
  await expect.poll(() => queries.at(-1)).toContain("window=30");
  await page.getByRole("checkbox", { name: "Exclude stock-out days" }).click();
  await expect.poll(() => queries.at(-1)).toContain("exclude_stockouts=true");
  await expect(table.locator("tr[data-row='i-CH-100:l-main']")).toContainText(
    "5 stock-out days excluded",
  );

  // ⓘ explainer.
  await table.getByRole("button", { name: "What is Sell-through?" }).click();
  await expect(page.getByRole("dialog", { name: "Sell-through" })).toContainText(
    "Sold ÷ (on hand at the start of the window + received in it).",
  );
  await page.keyboard.press("Escape");

  // Class filter.
  await page.getByRole("button", { name: "Dead 1" }).click();
  await expect.poll(() => queries.at(-1)).toContain("class=dead");
  await expect(table.locator("tbody tr")).toHaveCount(1);
  await page.getByRole("button", { name: "All 6" }).click();
  await expect(table.locator("tbody tr")).toHaveCount(6);

  // Sort.
  await table.getByRole("button", { name: "Sort by Velocity/day" }).click();
  await expect.poll(() => queries.at(-1)).toContain("sort=velocity&direction=desc");
  await expect(table.getByRole("columnheader", { name: /Velocity/ })).toHaveAttribute(
    "aria-sort",
    "descending",
  );

  // Select two rows: bulk bar, markdown disabled with its reason, write-down drafts.
  await table.getByRole("checkbox", { name: "Select RUG-8 Wool rug 8×10 at MAIN" }).click();
  await table.getByRole("checkbox", { name: "Select TB-200 Oak table at MAIN" }).click();
  const bar = page.getByRole("region", { name: "Actions on the selected rows" });
  await expect(bar).toContainText("2 selected");
  await expect(bar.getByRole("button", { name: "Create markdown scenario" })).toBeDisabled();
  await expect(bar).toContainText("Markdown scenarios arrive with price scenarios");
  await bar.getByRole("button", { name: "Create write-down draft" }).click();
  const dialog = page.getByRole("dialog", { name: "Create write-down adjustment draft" });
  await expect(dialog).toContainText("MAIN — draft 1");
  await expect(dialog.getByTestId("write-down-total")).toHaveText("$70.00");
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Create drafts" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "1 draft adjustment created" }),
  ).toBeVisible();
  expect(posts[0]).toMatchObject({
    items: [
      { item: "i-RUG-8", location: "l-main" },
      { item: "i-TB-200", location: "l-main" },
    ],
  });
  await expect(page.getByRole("link", { name: "Open draft MAIN" })).toHaveAttribute(
    "href",
    `/o/${ORG}/inventory/adjustments/adj-1`,
  );

  // Row menu: why this class.
  await rug.getByRole("button", { name: "Actions for RUG-8 Wool rug 8×10 at MAIN" }).click();
  await rug.getByRole("menuitem", { name: "Why this class?" }).click();
  await expect(page.getByRole("dialog", { name: "RUG-8 Wool rug 8×10 — Dead" })).toContainText(
    "No sale for 213 days while stock is on hand (Dead: 180 days or more).",
  );
});

test("movement & cover: 375 px cards", async ({ page }) => {
  await mockApi(page, [], []);
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(`/o/${ORG}/inventory/analytics/movement`);
  const cards = page.getByTestId("movement-cards");
  await expect(cards.locator("[data-card]")).toHaveCount(6);
  await expect(page.getByTestId("movement-table")).toBeHidden();
  const rug = cards.locator("[data-card='i-RUG-8:l-main']");
  await expect(rug).toContainText("No recent sales");
  await expect(rug).toContainText("Dead");
  await expect(rug).toContainText("on hand 9 · last sale 1 Apr 2026");
  await expectAccessible(page);
});
