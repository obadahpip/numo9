// Y-02-T41 — inventory reorder through the real routes (RNTL + MSW):
// T40: the ranking is the H-09 report's for the period (same order, same figures), metric toggle
// and period picker re-query the report, sparkline per row from `trend`, margin %; gated without
// Inventory; empty / error. T41: low-stock suggestions with EOQ and suggested quantities, pick
// lines, "Create PO draft" → ConfirmSheet → POST creates the drafts (one per supplier) →
// confirmation with a web link per draft; offline → needs connection.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import * as WebBrowser from "expo-web-browser";

import { webUrl } from "@/features/more/web";
import {
  BIRCH,
  entitlementsBody,
  entitlementsEndpoint,
  openMore,
  resetMoreState,
} from "@/test/more";
import { apiUrl, http, HttpResponse } from "@/test/msw";
import { goOnline } from "@/test/net";

jest.mock("expo-web-browser", () => ({
  openBrowserAsync: jest.fn(() => Promise.resolve({ type: "opened" })),
}));
jest.setTimeout(30_000);

const FEATURES = [
  "inventory.analytics.read",
  "inventory.items.read",
  "accounting.purchase_orders.write",
];

function suggestion(rule: string, name: string, extra: Record<string, unknown> = {}) {
  return {
    rule,
    item: { id: `i-${rule}`, code: rule.toUpperCase(), name },
    location: { id: "loc-1", name: "Main" },
    on_hand: "2",
    available: "2",
    on_order: "0",
    reorder_point: "5",
    reorder_qty: "10",
    max_level: null,
    alert_on: "available",
    eoq: "24",
    eoq_status: "ok",
    eoq_message: "",
    moq: null,
    base_qty: "24",
    qty: "24",
    below: true,
    covered: false,
    supplier: { id: "sup-1", name: "Velo Parts" },
    unit_cost: "3.5000",
    amount: "84.00",
    ...extra,
  };
}

const SUGGESTIONS = {
  count: 2,
  groups: [
    {
      supplier: { id: "sup-1", name: "Velo Parts" },
      total: "84.00",
      rows: [
        suggestion("r1", "Chain lube"),
        suggestion("r3", "Brake pads", {
          eoq: null,
          eoq_status: "pending",
          qty: "10",
          amount: "40.00",
        }),
      ],
    },
    {
      supplier: null,
      total: "0.00",
      rows: [
        suggestion("r2", "Tire boot", { supplier: null, covered: true, qty: "0", amount: "0.00" }),
      ],
    },
  ],
};

function reorderHandlers(posts: unknown[] = [], features = FEATURES) {
  return [
    entitlementsEndpoint(entitlementsBody(features)),
    http.get(apiUrl("/api/v1/o/:org/inventory/reorder/suggestions"), () =>
      HttpResponse.json(SUGGESTIONS),
    ),
    http.post(apiUrl("/api/v1/o/:org/inventory/reorder/purchase-orders"), async ({ request }) => {
      posts.push(await request.json());
      return HttpResponse.json(
        {
          orders: [
            {
              id: "po-1",
              status: "draft",
              supplier: { id: "sup-1", name: "Velo Parts" },
              lines: 1,
              total: "84.00",
              url: `/o/${BIRCH.id}/purchases/orders/po-1`,
            },
          ],
        },
        { status: 201 },
      );
    }),
  ];
}

beforeEach(() => {
  resetMoreState();
  jest.mocked(WebBrowser.openBrowserAsync).mockClear();
});

test("T41: suggestion → PO draft in one action, confirmation with the web link", async () => {
  const posts: unknown[] = [];
  const app = await openMore("/more", reorderHandlers(posts));
  await fireEvent.press(await screen.findByTestId("more-row-reorder"));
  await waitFor(() => expect(app.getPathname()).toBe("/inventory/reorder"));

  const chain = await screen.findByTestId("reorder-row-r1");
  expect(within(chain).getByText("EOQ 24")).toBeTruthy();
  expect(within(chain).getByText("Order 24")).toBeTruthy();
  expect(within(chain).getByText("$84.00")).toBeTruthy();
  expect(
    within(screen.getByTestId("reorder-row-r3")).getByText(
      "EOQ not available: the reorder quantity is used",
    ),
  ).toBeTruthy();
  expect(
    within(screen.getByTestId("reorder-row-r2")).getByText("Covered by open orders"),
  ).toBeTruthy();
  expect(screen.getByTestId("reorder-selected")).toHaveTextContent("2 items selected");

  // leave the brake pads out
  await fireEvent(screen.getByTestId("reorder-pick-r3"), "valueChange", false);
  expect(screen.getByTestId("reorder-selected")).toHaveTextContent("1 item selected");
  const expectedLines = [{ rule: "r1", qty: "24", supplier: "sup-1" }];

  await fireEvent.press(screen.getByTestId("reorder-create"));
  const sheet = await screen.findByTestId("reorder-confirm");
  expect(within(sheet).getByText("Create purchase order drafts?")).toBeTruthy();
  await fireEvent.press(within(sheet).getByText("Create drafts"));

  const done = await screen.findByTestId("reorder-created");
  expect(within(done).getByText("Draft purchase order created")).toBeTruthy();
  expect(posts).toEqual([{ lines: expectedLines }]);
  await fireEvent.press(within(done).getByTestId("reorder-open-po-1"));
  expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith(
    webUrl(`/o/${BIRCH.id}/purchases/orders/po-1`),
  );
});

test("T41: a role or package without purchase orders can't create drafts", async () => {
  await openMore(
    "/inventory/reorder",
    reorderHandlers([], ["inventory.analytics.read", "inventory.items.read"]),
  );
  expect(await screen.findByTestId("reorder-no-po")).toBeTruthy();
  expect(screen.queryByTestId("reorder-create")).toBeNull();
});

test("T41: offline → the offline screen; nothing is posted", async () => {
  const posts: unknown[] = [];
  await openMore("/inventory/reorder", reorderHandlers(posts));
  await screen.findByTestId("reorder-create");
  await goOnline(false);
  expect(await screen.findByTestId("offline-screen")).toBeTruthy();
  await goOnline(true);
  expect(posts).toEqual([]);
});
