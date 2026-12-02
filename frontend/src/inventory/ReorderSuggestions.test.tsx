import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { SuggestionRow, Suggestions } from "./reorderApi";
import { picksOf, ReorderSuggestions } from "./ReorderSuggestions";

/**
 * H-07-T13 — reorder suggestions: groups by supplier with the row figures, rows with a supplier
 * and a quantity pre-selected, `Space` toggles a focused row, a typed quantity and a chosen
 * supplier are sent, "Create draft POs" opens the review drawer and submits the drafts; the
 * empty state when every item is above its reorder point.
 */
afterEach(() => vi.unstubAllGlobals());

const loc = { id: "main", code: "MAIN", name: "Main Warehouse" };
const row = (over: Partial<SuggestionRow>): SuggestionRow => ({
  rule: "r1",
  item: { id: "i1", code: "CH-100", name: "Oak dining chair", sku: null, base_unit: "ea" },
  location: loc,
  on_hand: "12",
  available: "12",
  on_order: "6",
  reorder_point: "20",
  reorder_qty: "48",
  max_level: "120",
  alert_on: "on_hand",
  eoq: null,
  eoq_status: "off",
  moq: null,
  base_qty: "102",
  qty: "102",
  below: true,
  covered: false,
  supplier: { id: "cedar", name: "Cedar Supply Co." },
  unit_cost: "18.5000",
  amount: "1887.00",
  ...over,
});

const BODY: Suggestions = {
  count: 3,
  groups: [
    {
      supplier: { id: "cedar", name: "Cedar Supply Co." },
      total: "4191.00",
      rows: [
        row({}),
        row({
          rule: "r2",
          item: { id: "i2", code: "TB-200", name: "Maple table", sku: null, base_unit: "ea" },
          base_qty: "30",
          qty: "36",
          moq: "12",
          eoq_status: "unavailable",
        }),
      ],
    },
    {
      supplier: null,
      total: "60.00",
      rows: [
        row({
          rule: "r3",
          item: { id: "i3", code: "GL-100", name: "Wood glue", sku: null, base_unit: "ea" },
          supplier: null,
          qty: "20",
        }),
      ],
    },
  ],
};

function serve(suggestions: Suggestions = BODY) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        if (url.includes("/reorder/suggestions")) return { body: suggestions };
        if (url.includes("/locations")) return { body: { results: [], counts: {} } };
        if (url.includes("/contacts"))
          return {
            body: {
              results: [{ id: "maple", display_name: "Maple Hardware Ltd" }],
              count: 1,
              next_offset: null,
              role_counts: {},
            },
          };
        if (url.includes("/reorder/purchase-orders"))
          return {
            status: 201,
            body: {
              orders: [
                {
                  id: "po1",
                  status: "draft",
                  supplier: { id: "cedar", name: "Cedar Supply Co." },
                  lines: 2,
                  total: "4191.00",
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

test("groups, explainers and default selection", async () => {
  serve();
  renderWithIntl(<ReorderSuggestions org="acme" />);
  expect(await screen.findByText("3 to reorder")).toBeInTheDocument();
  const cedar = screen.getByRole("region", { name: "Cedar Supply Co." });
  expect(within(cedar).getByText("Cedar Supply Co. · 2 lines · est. 4191.00")).toBeInTheDocument();
  expect(within(cedar).getByText("30 → 36 (min. order 12)")).toBeInTheDocument();
  expect(within(cedar).getByText("EOQ not available yet — reorder qty used")).toBeInTheDocument();
  expect(screen.getByLabelText("Select CH-100 · Oak dining chair at Main Warehouse")).toBeChecked();
  const glue = screen.getByLabelText("Select GL-100 · Wood glue at Main Warehouse");
  expect(glue).not.toBeChecked();
  expect(glue).toBeDisabled(); // choose a supplier first
  expect(screen.getByRole("button", { name: "Create draft POs (2 lines)" })).toBeEnabled();
});

test("space toggles a row; F2: create draft POs, review drawer, submit", async () => {
  const user = userEvent.setup();
  const calls = serve();
  renderWithIntl(<ReorderSuggestions org="acme" />);
  await screen.findByText("3 to reorder");
  const chairRow = screen.getByText("CH-100 · Oak dining chair").closest("tr")!;
  chairRow.focus();
  fireEvent.keyDown(chairRow, { key: " " });
  expect(screen.getByRole("button", { name: "Create draft PO (1 line)" })).toBeEnabled();
  fireEvent.keyDown(chairRow, { key: " " });
  const qty = screen.getByLabelText("Quantity to order of TB-200 · Maple table at Main Warehouse");
  await user.clear(qty);
  await user.type(qty, "48");
  await user.click(screen.getByRole("button", { name: "Create draft POs (2 lines)" }));
  const drawer = await screen.findByRole("dialog", { name: "1 draft PO created" });
  expect(
    within(drawer).getByText("Draft PO · Cedar Supply Co. · 2 lines · 4191.00"),
  ).toBeInTheDocument();
  expect(within(drawer).getByRole("link", { name: "Open" })).toHaveAttribute(
    "href",
    "/o/acme/purchases/orders/po1",
  );
  const post = calls.find((c) => c.url.includes("/reorder/purchase-orders"))!;
  expect(post.body).toEqual({ lines: [{ rule: "r1" }, { rule: "r2", qty: "48" }] });
  await user.click(within(drawer).getByRole("button", { name: "Submit for approval" }));
  await waitFor(() =>
    expect(calls.some((c) => c.url.endsWith("/purchase-orders/po1/submit"))).toBe(true),
  );
  expect(await within(drawer).findByRole("status")).toHaveTextContent("Submitted for approval.");
});

test("picks: chosen supplier for a row without one", () => {
  const rows = BODY.groups.flatMap((g) => g.rows);
  expect(
    picksOf(rows, {
      r1: { selected: false, qty: "102", supplier: "cedar" },
      r3: { selected: true, qty: "20", supplier: "maple" },
    }),
  ).toEqual([{ rule: "r3", supplier: "maple" }]);
});

test("empty state when every item is above its point", async () => {
  serve({ count: 0, groups: [] });
  renderWithIntl(<ReorderSuggestions org="acme" />);
  expect(await screen.findByText("Every item is above its reorder point.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Create draft POs (0 lines)" })).toBeDisabled();
});
