import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { SuggestionRow, Suggestions } from "./reorderApi";
import { ReorderSuggestions } from "./ReorderSuggestions";

/**
 * H-11-T13 — the EOQ extension of the reorder suggestions: version banner, SS and EOQ reorder
 * point columns, the withheld note, the ⓘ explainer (formulas, versions, inputs with units,
 * results, MOQ rounding, notes), one-click "Create PO" per row (the draft PO opens) and "Create
 * PO for <supplier>" per group (review drawer).
 */
afterEach(() => vi.unstubAllGlobals());

const EOQ_REF = {
  id: "f2", key: "inventory.eoq", version: 2, name: "Client EOQ", scope: "practice" as const,
  owner: "Profitex", is_default: false, approved_at: "2026-11-12T15:00:00Z",
}; // prettier-ignore
const loc = { id: "main", code: "MAIN", name: "Main Warehouse" };
const row = (over: Partial<SuggestionRow>): SuggestionRow => ({
  rule: "r1",
  item: { id: "i1", code: "CH-100", name: "Oak dining chair", sku: null, base_unit: "ea" },
  location: loc,
  on_hand: "5",
  available: "5",
  on_order: "0",
  reorder_point: "20",
  reorder_qty: "48",
  max_level: null,
  alert_on: "on_hand",
  eoq: "244.95",
  eoq_status: "used",
  moq: "12",
  base_qty: "244.95",
  qty: "252",
  below: true,
  covered: false,
  supplier: { id: "cedar", name: "Cedar Supply Co." },
  unit_cost: "18.5000",
  amount: "4662.00",
  eoq_message: "",
  safety_stock: "14.8",
  eoq_reorder_point: "44.39",
  formula_versions: { "inventory.eoq": EOQ_REF },
  explanation: {
    status: "ok", message: "", eoq: "244.95", safety_stock: "14.80", reorder_point: "44.39",
    qty: "252", moq: "12", inputs: {},
    notes: [{ code: "lead_time_default", text: "No supplier lead time: the organisation default of 14 days is used." }],
    formulas: [{
      ...EOQ_REF, expression: "sqrt(2*D*S/H)", unit: "units/order", result: "244.95",
      inputs: [
        { name: "D", label: "Annual demand", unit: "units/year", value: "1200" },
        { name: "S", label: "Ordering cost", unit: "CAD/order", value: "50" },
      ],
    }],
  },
  ...over,
}); // prettier-ignore

const BODY: Suggestions = {
  count: 2,
  groups: [
    {
      supplier: { id: "cedar", name: "Cedar Supply Co." },
      total: "4849.20",
      rows: [
        row({}),
        row({
          rule: "r2",
          item: { id: "i2", code: "PT-500", name: "Stain", sku: null, base_unit: "ea" },
          eoq: null,
          eoq_status: "withheld",
          eoq_message: "No demand for PT-500 (D = 0).",
          qty: "24",
          safety_stock: null,
          eoq_reorder_point: null,
          formula_versions: {},
          explanation: null,
        }),
      ],
    },
  ],
};

function serve() {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        if (url.includes("/reorder/suggestions")) return { body: BODY };
        if (url.includes("/locations")) return { body: { results: [], counts: {} } };
        if (url.includes("/contacts"))
          return { body: { results: [], count: 0, next_offset: null, role_counts: {} } };
        if (url.includes("/reorder/purchase-orders"))
          return {
            status: 201,
            body: {
              orders: [
                {
                  id: "po1",
                  status: "draft",
                  supplier: { id: "cedar", name: "Cedar Supply Co." },
                  lines: (body as { lines: unknown[] }).lines.length,
                  total: "4662.00",
                  url: "/o/acme/purchases/orders/po1",
                },
              ],
            },
          };
        return { body: {} };
      }),
    ),
  );
  return calls;
}

test("banner, EOQ columns, withheld note and the explainer", async () => {
  const user = userEvent.setup();
  serve();
  renderWithIntl(<ReorderSuggestions org="acme" />);
  const banner = await screen.findByText("Using EOQ formula v2 — Profitex, approved 2026-11-12");
  expect(banner.closest("[data-eoq-banner]")!.querySelector("a")).toHaveAttribute(
    "href",
    "/o/acme/settings/formulas",
  );
  const chair = screen.getByText("CH-100 · Oak dining chair").closest("tr")!;
  expect(chair.querySelector("[data-safety-stock]")).toHaveTextContent("14.8");
  expect(chair.querySelector("[data-eoq-rop]")).toHaveTextContent("44.39");
  expect(within(chair).getByText("EOQ 244.95")).toBeInTheDocument();
  const stain = screen.getByText("PT-500 · Stain").closest("tr")!;
  expect(within(stain).getByText("EOQ withheld — reorder qty used")).toHaveAttribute(
    "title",
    "No demand for PT-500 (D = 0).",
  );
  await user.click(
    screen.getByRole("button", { name: "How CH-100 · Oak dining chair was calculated" }),
  );
  const dialog = await screen.findByRole("dialog", { name: "EOQ of CH-100 · Oak dining chair" });
  expect(within(dialog).getByText("Client EOQ — v2 (Profitex)")).toBeInTheDocument();
  expect(within(dialog).getByText("sqrt(2*D*S/H)")).toBeInTheDocument();
  expect(within(dialog).getByText("D = 1200 units/year — Annual demand")).toBeInTheDocument();
  expect(within(dialog).getByText("Result: 244.95 units/order")).toBeInTheDocument();
  expect(
    within(dialog).getByText("Suggested quantity 252 (rounded up to packs of 12)"),
  ).toBeInTheDocument();
  expect(within(dialog).getByText(/organisation default of 14 days/)).toBeInTheDocument();
});

test("F2: one-click Create PO opens the draft; grouped Create PO opens the review", async () => {
  const user = userEvent.setup();
  const calls = serve();
  const navigate = vi.fn();
  renderWithIntl(<ReorderSuggestions org="acme" navigate={navigate} />);
  await user.click(
    await screen.findByRole("button", { name: "Create PO for CH-100 · Oak dining chair" }),
  );
  await waitFor(() => expect(navigate).toHaveBeenCalledWith("/o/acme/purchases/orders/po1"));
  const one = calls.find((c) => c.url.includes("/reorder/purchase-orders"))!;
  expect(one.body).toEqual({ lines: [{ rule: "r1" }] });

  await user.click(screen.getByRole("button", { name: "Create PO for Cedar Supply Co." }));
  expect(await screen.findByRole("dialog", { name: "1 draft PO created" })).toBeInTheDocument();
  const grouped = calls.filter((c) => c.url.includes("/reorder/purchase-orders"))[1]!;
  expect(grouped.body).toEqual({ lines: [{ rule: "r1" }, { rule: "r2" }] });
  expect(navigate).toHaveBeenCalledTimes(1);
});
