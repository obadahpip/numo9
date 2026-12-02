import { screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import type { Catalogue, ReportBody } from "../api";
import { ORG, serveJson, summary } from "../fixtures";
import { ReportRunner } from "../ReportRunner";

/**
 * H-07-T15 — stock reports in the shared runner: the valuation opens as at today with its group
 * by and location parameters, no book switch and no book / basis label; its tie-out footer is in
 * the table and the GL tie-out card is green (red with the difference otherwise); the export
 * links (PDF / XLSX / CSV) carry the screen's parameters, so the files are the screen; the aging
 * report has its measure parameter.
 */
afterEach(() => vi.unstubAllGlobals());

const VALUATION = summary({
  id: "inventory_valuation",
  slug: "inventory-valuation",
  name: "Inventory valuation",
  category: "inventory",
  feature: "inventory.items.read",
  product: "inventory",
  product_name: "Inventory",
  params: [
    { name: "as_of", kind: "date", default: null, choices: [], required: false },
    {
      name: "group_by",
      kind: "choice",
      default: "item",
      choices: ["item", "category", "location"],
      required: false,
    },
    { name: "location", kind: "text", default: null, choices: [], required: false },
  ],
});
const AGING = summary({
  ...VALUATION,
  id: "stock_aging",
  slug: "stock-aging",
  name: "Stock aging",
  params: [
    ...VALUATION.params,
    {
      name: "measure",
      kind: "choice",
      default: "value",
      choices: ["value", "quantity"],
      required: false,
    },
  ],
});
const CATALOGUE: Catalogue = {
  categories: [{ key: "inventory", reports: [VALUATION, AGING] }],
  favourites: [],
  drafts: [],
  published: [],
  custom: [],
};

const total = (key: string, label: string, values: (string | null)[]) => ({
  key,
  label,
  kind: "total" as const,
  level: 0,
  values,
  drill: null,
});

function body(difference: string): ReportBody {
  return {
    report: "inventory_valuation",
    params: { as_of: "2026-12-02", group_by: "item", location: null },
    columns: [
      { key: "quantity", label: "Quantity" },
      { key: "unit_cost", label: "Unit cost" },
      { key: "value", label: "Value" },
    ],
    rows: [
      {
        key: "method",
        label: "Costing method: Moving average",
        kind: "text",
        level: 0,
        values: [],
        drill: null,
      },
      {
        key: "item:1",
        label: "CH-100 · Oak dining chair — Moving average",
        kind: "row",
        level: 0,
        values: ["23.00", "18.40", "423.20"],
        drill: null,
      },
    ],
    totals: [
      total("total", "Total stock value", ["23.00", null, "423.20"]),
      total("gl", "GL inventory balance", [null, null, "423.20"]),
      total("difference", "Difference (stock value − GL)", [null, null, difference]),
    ],
    header: {
      title: "Inventory valuation",
      display_name: "Maple & Pine Supply Co.",
      legal_name: "",
      period_label: "As at 2 Dec 2026",
      status_label: "",
      basis_label: "Basis: Accrual (organisation default)",
      book_label: "Accounting book",
    },
    notes: "",
    unplaced_notes: [],
    alerts: [],
  } as ReportBody;
}

function serve(run: ReportBody) {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.endsWith("/reports")) return { body: CATALOGUE };
        if (url.includes("/inventory/locations"))
          return {
            body: {
              results: [{ id: "mtl", code: "MTL", name: "Montréal Store", status: "active" }],
              counts: {},
            },
          };
        return { body: run };
      }),
    ),
  );
  return urls;
}

it("valuation: parameters, no book, tie-out footer and card, exports = screen", async () => {
  const urls = serve(body("0.00"));
  renderWithIntl(<ReportRunner org={ORG} slug="inventory-valuation" />);
  const table = await screen.findByRole("table", { name: "Inventory valuation" });
  expect(within(table).getByText("Total stock value")).toBeVisible();
  expect(within(table).getByText("GL inventory balance")).toBeVisible();
  expect(screen.getByRole("combobox", { name: "Group by" })).toBeVisible();
  expect(screen.getByRole("combobox", { name: "Location" })).toBeVisible();
  expect(screen.queryByRole("group", { name: "Book" })).toBeNull();
  expect(screen.queryByText("Accounting book")).toBeNull();
  expect(screen.queryByText("Basis: Accrual (organisation default)")).toBeNull();
  expect(screen.getByText(/isn't book-specific/)).toBeVisible();
  const card = document.querySelector("[data-tie-out]")!;
  expect(card).toHaveAttribute("data-tie-out", "ties");
  expect(card).toHaveTextContent("Ties to the GL");
  const run = urls.find((u) => u.includes("/inventory-valuation/run"))!;
  expect(run).toContain("group_by=item");
  const links = screen
    .getAllByRole("link")
    .filter((a) => a.getAttribute("href")?.includes("/export"));
  expect(
    links.map((a) => new URL(a.getAttribute("href")!, "http://x").searchParams.get("file")),
  ).toEqual(["pdf", "xlsx", "csv"]);
  for (const link of links) {
    const href = new URL(link.getAttribute("href")!, "http://x");
    expect(href.pathname).toBe(`/api/v1/o/${ORG}/reports/inventory-valuation/export`);
    expect(href.searchParams.get("group_by")).toBe("item");
    expect(href.searchParams.get("as_of")).toBe(new URL(run, "http://x").searchParams.get("as_of"));
  }
});

it("valuation: a difference turns the card red", async () => {
  serve(body("-0.01"));
  renderWithIntl(<ReportRunner org={ORG} slug="inventory-valuation" />);
  await screen.findByRole("table", { name: "Inventory valuation" });
  const card = document.querySelector("[data-tie-out]")!;
  expect(card).toHaveAttribute("data-tie-out", "differs");
  expect(card).toHaveTextContent("Differs from the GL by");
});

it("stock aging: measure parameter", async () => {
  serve({ ...body("0.00"), totals: [] });
  renderWithIntl(<ReportRunner org={ORG} slug="stock-aging" />);
  expect(await screen.findByRole("combobox", { name: "Show" })).toBeVisible();
  expect(document.querySelector("[data-tie-out]")).toBeNull();
});
