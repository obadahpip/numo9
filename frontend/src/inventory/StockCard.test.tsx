import { screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { StockBadge } from "@/items/ItemList";
import { renderWithIntl } from "@/test/intl";

import { csvOf, pivotRows } from "./OnHandPivot";
import { ItemTabs, StockCard } from "./StockCard";

/**
 * H-03-T11 / T12 — the stock card shows the API's tiles and running quantities with drill links;
 * the item's Details | Stock tabs; the list badge shows on hand from the stock levels; the pivot
 * builds one row per item (with every location's figure) and exports what is shown.
 */
afterEach(() => vi.unstubAllGlobals());

const ORG = "acme";
const ITEM = "11111111-1111-4111-8111-111111111111";

const movement = (id: string, over: Record<string, unknown>) => ({
  id,
  date: "2026-11-02",
  type: "receipt",
  type_label: "Receipt",
  item: { id: ITEM, code: "CH-100", name: "Oak dining chair", sku: null, base_unit: "ea" },
  location: { id: "main", code: "MAIN", name: "Main Warehouse" },
  qty: "10",
  qty_in: "10",
  qty_out: null,
  unit_cost: "5",
  total_cost: "50.00",
  source: {
    type: "purchases.goods_receipt",
    id: "r1",
    label: "Receipt PO-0088",
    url: "/o/x/purchases/orders/p1",
  },
  journal: { id: "j1", number: "JE-000012", url: "/o/x/accounting/journals/j1" },
  reversal_of: null,
  reversed_by: null,
  description: "",
  created_at: "2026-11-02T10:00:00Z",
  ...over,
});

function serveCard() {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.includes("/locations")) return { body: { results: [], counts: {} } };
        return {
          body: {
            item: {
              id: ITEM,
              code: "CH-100",
              name: "Oak dining chair",
              sku: null,
              base_unit: "ea",
              allow_backorder: false,
            },
            tiles: { on_hand: "6", reserved: "1", available: "5", on_order: "4" },
            opening: "0",
            closing: "6",
            results: [
              { ...movement("m1", {}), running: "10" },
              {
                ...movement("m2", {
                  type: "issue",
                  type_label: "Issue",
                  qty: "-4",
                  qty_in: null,
                  qty_out: "4",
                  total_cost: "-20.00",
                  source: {
                    type: "sales.invoice_revision",
                    id: "v1",
                    label: "Invoice INV-0412",
                    url: "/o/x/sales/invoices/i1",
                  },
                }),
                running: "6",
              },
            ],
          },
        };
      }),
    ),
  );
}

test("stock card: tiles, running quantity and drill links", async () => {
  serveCard();
  renderWithIntl(<StockCard org={ORG} item={ITEM} />);
  const table = await screen.findByRole("table");
  const rows = within(table).getAllByRole("row");
  expect(rows.map((r) => r.querySelector("[data-running]")?.textContent ?? "")).toEqual([
    "",
    "0",
    "10",
    "6",
    "6",
  ]);
  expect(within(table).getByRole("link", { name: "Invoice INV-0412" })).toHaveAttribute(
    "href",
    "/o/x/sales/invoices/i1",
  );
  expect(within(table).getAllByRole("link", { name: "JE-000012" })).toHaveLength(2);
  expect(screen.getByText("6 ea", { selector: "[data-tile]" })).toBeInTheDocument();
  expect(screen.getByText(/Back-ordering is off/)).toBeInTheDocument();
});

test("item tabs and the list badge wired to stock levels", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: {} }))));
  renderWithIntl(
    <>
      <ItemTabs org={ORG} item={ITEM} current="stock" />
      <StockBadge row={{ type: "tracked", on_hand: "46" }} />
      <StockBadge row={{ type: "service", on_hand: null }} />
    </>,
  );
  const stock = screen.getByRole("link", { name: "Stock" });
  expect(stock).toHaveAttribute("aria-current", "page");
  expect(stock).toHaveAttribute("href", `/o/${ORG}/inventory/items/${ITEM}/stock`);
  expect(screen.getByRole("link", { name: "Details" })).not.toHaveAttribute("aria-current");
  await waitFor(() => expect(screen.getByText(/46/)).toBeInTheDocument());
});

test("pivot rows and CSV export", () => {
  const body = {
    as_at: null,
    locations: [
      { id: "main", code: "MAIN", name: "Main" },
      { id: "mtl", code: "MTL", name: "Montréal" },
    ] as never,
    items: [
      { id: "a", code: "CH-100", name: "Chair, oak", sku: null, base_unit: "ea" },
      { id: "b", code: "TB-200", name: "Table", sku: null, base_unit: "ea" },
    ],
    results: [
      {
        item: "a",
        location: "main",
        qty_on_hand: "6",
        qty_reserved: "1",
        qty_available: "5",
        qty_on_order: "0",
      },
      {
        item: "a",
        location: "mtl",
        qty_on_hand: "2",
        qty_reserved: "0",
        qty_available: "2",
        qty_on_order: "3",
      },
    ],
  };
  const rows = pivotRows(body);
  expect(rows.map((r) => [r.item.code, r.onHand, r.reserved, r.onOrder])).toEqual([
    ["CH-100", 8, 1, 3],
    ["TB-200", 0, 0, 0],
  ]);
  expect(csvOf(rows, body.locations)).toBe(
    'code,name,unit,MAIN,MTL,on_hand,reserved\nCH-100,"Chair, oak",ea,6,2,8,1\nTB-200,Table,ea,0,0,0,0\n',
  );
});
