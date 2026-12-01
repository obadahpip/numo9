import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { CostExplanation } from "./costingApi";
import { StockCard } from "./StockCard";
import { Explanation, WhyThisCost } from "./WhyThisCost";

/**
 * H-05-T15 — "Why this cost?": the popover shows the values the cost-explain API returns, as
 * returned (average arithmetic; FIFO layers; corrections and the effective cost), and the stock
 * card offers it on every row with a value.
 */
afterEach(() => vi.unstubAllGlobals());

const ORG = "acme";
const MOVE = "22222222-2222-4222-8222-222222222222";

const average: CostExplanation = {
  movement: MOVE,
  type: "issue",
  date: "2026-11-12",
  method: "average",
  method_label: "Moving average",
  per_location: false,
  scope: null,
  cost_basis: "costing",
  cost_basis_label: "Costing method",
  before: { qty: "20", value: "1060.00", average: "53.000000" },
  qty: "-4",
  unit_cost: "53.000000",
  total_cost: "-212.00",
  effective_total: "-216.00",
  effective_unit_cost: "54.000000",
  expected_total: "-216.00",
  recalculation_pending: false,
  backordered: "0",
  layers: [],
  fills: [],
  corrections: [
    {
      id: "c1",
      date: "2026-11-18",
      amount: "-4.00",
      description: "back-dated change of 2026-11-10",
      journal: null,
    },
  ],
};

const fifo: CostExplanation = {
  ...average,
  method: "fifo",
  method_label: "FIFO (first in, first out)",
  per_location: true,
  scope: { id: "main", code: "MAIN", name: "Main Warehouse" },
  before: { qty: "16", value: "860.00", average: "50.000000" },
  qty: "-8",
  unit_cost: "51.500000",
  total_cost: "-412.00",
  effective_total: "-412.00",
  effective_unit_cost: "51.500000",
  layers: [
    {
      receipt: "r1",
      date: "2026-11-02",
      qty: "6",
      unit_cost: "50.000000",
      value: "300.00",
      opening: false,
    },
    {
      receipt: "r2",
      date: "2026-11-09",
      qty: "2",
      unit_cost: "56.000000",
      value: "112.00",
      opening: false,
    },
  ],
  corrections: [],
};

test("popover values = API: average arithmetic, corrections, effective cost", () => {
  renderWithIntl(<Explanation body={average} />);
  const box = document.querySelector(`[data-explanation="${MOVE}"]`) as HTMLElement;
  expect(within(box).getByText("Moving average, organisation-wide · Costing method")).toBeTruthy();
  expect(box.querySelector("[data-why-before]")?.textContent).toBe("On hand 20 · value 1060.00");
  expect(box.querySelector("[data-why-average]")?.textContent).toBe(
    "Average = 1060.00 ÷ 20 = 53.000000",
  );
  expect(box.querySelector("[data-why-movement]")?.textContent).toBe("-4 × 53.000000 = -212.00");
  expect(box.querySelector("[data-why-corrections]")?.textContent).toBe(
    "2026-11-18 · -4.00 · back-dated change of 2026-11-10",
  );
  expect(box.querySelector("[data-why-effective]")?.textContent).toBe(
    "Effective cost -216.00 (54.000000 each)",
  );
  expect(box.querySelector("[data-why-layers]")).toBeNull();
});

test("popover values = API: FIFO layers oldest first", () => {
  renderWithIntl(<Explanation body={fifo} />);
  const items = Array.from(document.querySelectorAll("[data-why-layers] li")).map(
    (li) => li.textContent,
  );
  expect(items).toEqual([
    "Receipt of 2026-11-02: 6 × 50.000000 = 300.00",
    "Receipt of 2026-11-09: 2 × 56.000000 = 112.00",
  ]);
  expect(document.querySelector("[data-why-scope]")?.textContent).toBe(
    "FIFO (first in, first out), at Main Warehouse · Costing method",
  );
  expect(document.querySelector("[data-why-average]")).toBeNull();
});

test("the button fetches the movement's explanation and shows it", async () => {
  const fetched: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        fetched.push(url);
        return { body: average };
      }),
    ),
  );
  renderWithIntl(<WhyThisCost org={ORG} movement={MOVE} cost="53.000000" />);
  await userEvent.click(screen.getByRole("button", { name: "Why this cost?" }));
  const dialog = await screen.findByRole("dialog", { name: "Why 54.000000?" });
  await waitFor(() =>
    expect(dialog.querySelector("[data-why-average]")?.textContent).toBe(
      "Average = 1060.00 ÷ 20 = 53.000000",
    ),
  );
  expect(fetched.some((u) => u.endsWith(`/inventory/movements/${MOVE}/cost-explain`))).toBe(true);
});

test("the stock card offers Why this cost? on rows with a value only", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.includes("/locations")) return { body: { results: [], counts: {} } };
        return {
          body: {
            item: {
              id: "i1",
              code: "CH-100",
              name: "Oak dining chair",
              sku: null,
              base_unit: "ea",
              allow_backorder: false,
            },
            tiles: { on_hand: "16", reserved: "0", available: "16", on_order: "0" },
            opening: "0",
            closing: "16",
            results: [
              {
                id: MOVE,
                date: "2026-11-12",
                type: "issue",
                type_label: "Issue",
                item: {
                  id: "i1",
                  code: "CH-100",
                  name: "Oak dining chair",
                  sku: null,
                  base_unit: "ea",
                },
                location: { id: "main", code: "MAIN", name: "Main Warehouse" },
                qty: "-4",
                qty_in: null,
                qty_out: "4",
                unit_cost: "53.000000",
                total_cost: "-212.00",
                running: "16",
                source: null,
                journal: null,
                reversal_of: null,
                reversed_by: null,
                description: "",
                created_at: "",
                cost_basis: "costing",
                adjusts: null,
              },
              {
                id: "t1",
                date: "2026-11-13",
                type: "transfer_in",
                type_label: "Transfer in",
                item: {
                  id: "i1",
                  code: "CH-100",
                  name: "Oak dining chair",
                  sku: null,
                  base_unit: "ea",
                },
                location: { id: "main", code: "MAIN", name: "Main Warehouse" },
                qty: "0",
                qty_in: null,
                qty_out: null,
                unit_cost: "0",
                total_cost: "0.00",
                running: "16",
                source: null,
                journal: null,
                reversal_of: null,
                reversed_by: null,
                description: "",
                created_at: "",
                cost_basis: "transfer",
                adjusts: null,
              },
            ],
          },
        };
      }),
    ),
  );
  renderWithIntl(<StockCard org={ORG} item="i1" />);
  await waitFor(() => expect(document.querySelector(`[data-why="${MOVE}"]`)).not.toBeNull());
  expect(document.querySelector('[data-why="t1"]')).toBeNull();
});
