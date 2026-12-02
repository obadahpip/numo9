import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { LowStockBadge, StockBadge } from "@/items/ItemList";
import { renderWithIntl } from "@/test/intl";

import { invalidFields, ReorderCard, rulesOf } from "./ReorderCard";
import type { ItemRules } from "./reorderApi";

/**
 * H-07-T12 — the reorder card on the item's Stock tab: one row per location with the rule's
 * fields, stock now and the low-stock chip; "Save rules" PUTs the rows with values (an emptied
 * row drops its rule) and shows the API's refusal; the items list shows a red "Low stock" badge
 * with the number of locations below their point.
 */
afterEach(() => vi.unstubAllGlobals());

const ORG = "acme";
const ITEM = "11111111-1111-4111-8111-111111111111";

const RULES: ItemRules = {
  item: { id: ITEM, code: "CH-100", name: "Oak dining chair", sku: null, base_unit: "ea" },
  tracked: true,
  locations: [
    {
      location: { id: "main", code: "MAIN", name: "Main Warehouse" },
      rule: {
        id: "r1",
        reorder_point: "20",
        reorder_qty: "48",
        max_level: "120",
        use_eoq: false,
        alert_on: "on_hand",
      },
      on_hand: "14",
      available: "14",
      alert: {
        id: "a1",
        status: "open",
        qty: "14",
        reorder_point: "20",
        basis: "on_hand",
        opened_at: "2026-11-28T10:00:00Z",
        resolved_at: null,
      },
    },
    {
      location: { id: "mtl", code: "MTL", name: "Montréal Store" },
      rule: null,
      on_hand: "9",
      available: "9",
      alert: null,
    },
  ],
};

function serve(put?: (body: unknown) => { status?: number; body: unknown }) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        if (method === "PUT" && put) return put(body);
        return { body: RULES };
      }),
    ),
  );
  return calls;
}

test("rows, stock now and the low-stock chip", async () => {
  serve();
  renderWithIntl(<ReorderCard org={ORG} item={ITEM} />);
  const main = await screen.findByText("MAIN · Main Warehouse");
  const row = main.closest("tr")!;
  expect(within(row).getByLabelText("Reorder point at Main Warehouse")).toHaveValue("20");
  expect(within(row).getByLabelText("Max level at Main Warehouse")).toHaveValue("120");
  expect(within(row).getByText("Low stock · below 20")).toBeInTheDocument();
  const store = screen.getByText("MTL · Montréal Store").closest("tr")!;
  expect(within(store).getByLabelText("Reorder point at Montréal Store")).toHaveValue("");
  expect(within(store).queryByText(/Low stock/)).toBeNull();
  expect(screen.getByRole("link", { name: "See reorder suggestions" })).toHaveAttribute(
    "href",
    "/o/acme/inventory/reorder",
  );
});

test("save sends the rows with values and shows refusals", async () => {
  const user = userEvent.setup();
  let answer: { status?: number; body: unknown } = { body: RULES };
  const calls = serve(() => answer);
  renderWithIntl(<ReorderCard org={ORG} item={ITEM} />);
  const field = await screen.findByLabelText("Reorder point at Montréal Store");
  await user.type(field, "6");
  await user.type(screen.getByLabelText("Reorder qty at Montréal Store"), "12");
  await user.click(screen.getByRole("button", { name: "Save rules" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Reorder rules saved."));
  const put = calls.find((c) => c.method === "PUT")!;
  expect(put.url).toBe(`/api/v1/o/acme/inventory/items/${ITEM}/reorder-rules`);
  expect(put.body).toEqual({
    rules: [
      {
        location: "main",
        reorder_point: "20",
        reorder_qty: "48",
        max_level: "120",
        use_eoq: false,
        alert_on: "on_hand",
      },
      {
        location: "mtl",
        reorder_point: "6",
        reorder_qty: "12",
        max_level: null,
        use_eoq: false,
        alert_on: "on_hand",
      },
    ],
  });
  answer = {
    status: 400,
    body: {
      code: "inventory.reorder.max_below_point",
      detail: "The max level can't be below the reorder point (20).",
    },
  };
  await user.click(screen.getByRole("button", { name: "Save rules" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("can't be below the reorder point");
});

test("helpers: emptied rows drop their rule, bad numbers are flagged", () => {
  const empty = {
    location: "x",
    reorder_point: "",
    reorder_qty: "",
    max_level: "",
    use_eoq: false,
    alert_on: "on_hand" as const,
  };
  expect(rulesOf([empty])).toEqual([]);
  expect(rulesOf([{ ...empty, reorder_qty: "5" }])[0]).toMatchObject({ reorder_point: "0" });
  expect(invalidFields({ ...empty, reorder_point: "-1", max_level: "abc" })).toEqual([
    "reorder_point",
    "max_level",
  ]);
});

test("items list: low-stock badge with the number of locations", () => {
  renderWithIntl(
    <>
      <StockBadge row={{ type: "tracked", on_hand: "23", low_stock: 2 }} />
      <LowStockBadge count={0} />
    </>,
  );
  const badge = screen.getByText("Low stock · 2").closest("[data-low-stock]");
  expect(badge).toHaveAttribute("title", "2 locations are below the reorder point");
  expect(screen.getAllByText(/Low stock/)).toHaveLength(1);
});
