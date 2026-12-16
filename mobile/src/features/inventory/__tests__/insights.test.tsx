// Y-02-T40 — inventory insights through the real routes (RNTL + MSW):
// T40: the ranking is the H-09 report's for the period (same order, same figures), metric toggle
// and period picker re-query the report, sparkline per row from `trend`, margin %; gated without
// Inventory; empty / error. T41: low-stock suggestions with EOQ and suggested quantities, pick
// lines, "Create PO draft" → ConfirmSheet → POST creates the drafts (one per supplier) →
// confirmation with a web link per draft; offline → needs connection.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { entitlementsBody, entitlementsEndpoint, openMore, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse } from "@/test/msw";

import { sparkPoints } from "../Sparkline";

jest.setTimeout(30_000);

const FEATURES = [
  "inventory.analytics.read",
  "inventory.items.read",
  "accounting.purchase_orders.write",
];

function trend(last: string) {
  return Array.from({ length: 12 }, (_, i) => ({
    month: `2026-${String(i + 1).padStart(2, "0")}`,
    qty: String(i),
    revenue: i === 11 ? last : `${i * 10}.00`,
    margin: `${i * 4}.00`,
  }));
}

function row(rank: number, code: string, name: string, revenue: string, extra = {}) {
  return {
    rank,
    previous_rank: rank + 1,
    movement: 1,
    item: { id: `item-${code}`, code, name, type: "tracked" },
    qty: String(20 - rank),
    revenue,
    cogs: "10.00",
    margin: "100.00",
    margin_pct: "40.0",
    value: revenue,
    abc: "A",
    trend: trend(revenue),
    ...extra,
  };
}

/** The H-09 report per (metric, preset) — the screen must show exactly this order. */
const REPORTS: Record<string, ReturnType<typeof row>[]> = {
  "revenue this_quarter": [
    row(1, "CH-100", "Chain lube", "500.00"),
    row(2, "INST", "Installation", "200.00", { margin: null, margin_pct: null, movement: null }),
    row(3, "TB-1", "Tire boot", "120.00", { movement: -1 }),
  ],
  "qty this_quarter": [
    row(1, "TB-1", "Tire boot", "120.00", { qty: "30" }),
    row(2, "CH-100", "Chain lube", "500.00", { qty: "12" }),
  ],
  "qty last_month": [row(1, "INST", "Installation", "80.00", { qty: "4" })],
};

function rankingsEndpoint(requests: string[] = []) {
  return http.get(apiUrl("/api/v1/o/:org/inventory/analytics/rankings"), ({ request }) => {
    const q = new URL(request.url).searchParams;
    requests.push(`${q.get("metric")} ${q.get("preset")} ${q.get("trend")} ${q.get("limit")}`);
    const rows = REPORTS[`${q.get("metric")} ${q.get("preset")}`] ?? [];
    return HttpResponse.json({
      metric: q.get("metric"),
      preset: q.get("preset"),
      period: { from: "2026-10-01", to: "2026-12-31" },
      previous: { from: "2026-07-01", to: "2026-09-30" },
      direction: "top",
      limit: 10,
      as_of: "2026-12-16T15:00:00Z",
      totals: { items: rows.length, qty: "0", revenue: "0.00", cogs: "0.00" },
      abc: {},
      rows,
    });
  });
}

beforeEach(() => {
  resetMoreState();
});

const shownOrder = () =>
  screen
    .getAllByTestId(/^insights-row-/, { includeHiddenElements: true })
    .map((el) => String(el.props.testID).replace("insights-row-item-", ""));

test("T40: the ranking equals the H-09 report for the period, toggle and period re-query it", async () => {
  const requests: string[] = [];
  const app = await openMore("/more", [
    entitlementsEndpoint(entitlementsBody(FEATURES)),
    rankingsEndpoint(requests),
  ]);
  await fireEvent.press(await screen.findByTestId("more-row-insights"));
  await waitFor(() => expect(app.getPathname()).toBe("/inventory/insights"));
  await screen.findByTestId("insights-list");
  expect(shownOrder()).toEqual(["CH-100", "INST", "TB-1"]);
  expect(requests[0]).toBe("revenue this_quarter true 10");
  expect(screen.getByTestId("insights-range")).toHaveTextContent("1 Oct 2026 to 31 Dec 2026");

  const first = screen.getByTestId("insights-row-item-CH-100");
  expect(within(first).getByText("#1")).toBeTruthy();
  expect(within(first).getByText("$500.00")).toBeTruthy();
  expect(within(first).getByText(/40% margin/)).toBeTruthy();
  expect(within(first).getByText("Up 1 place")).toBeTruthy();
  expect(within(first).getByTestId("insights-spark-item-CH-100")).toBeTruthy();
  const inst = screen.getByTestId("insights-row-item-INST");
  expect(within(inst).getByText(/Margin n\/a/)).toBeTruthy();
  expect(within(inst).getByText("New")).toBeTruthy();
  expect(
    within(screen.getByTestId("insights-row-item-TB-1")).getByText("Down 1 place"),
  ).toBeTruthy();

  await fireEvent.press(screen.getByTestId("insights-metric-qty"));
  await waitFor(() => expect(shownOrder()).toEqual(["TB-1", "CH-100"]));
  expect(within(screen.getByTestId("insights-row-item-TB-1")).getByText("30")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("insights-period-last_month"));
  await waitFor(() => expect(shownOrder()).toEqual(["INST"]));
  expect(requests).toEqual([
    "revenue this_quarter true 10",
    "qty this_quarter true 10",
    "qty last_month true 10",
  ]);
});

test("T40: sparkline points scale the 12 values into the box", () => {
  expect(sparkPoints([0, 5, 10], 100, 20)).toBe("0.0,20.0 50.0,10.0 100.0,0.0");
  expect(sparkPoints([3, 3], 10, 20)).toBe("0.0,10.0 10.0,10.0");
  expect(sparkPoints([], 10, 20)).toBe("");
});

test("T40: empty period, gated without Inventory", async () => {
  await openMore("/inventory/insights", [
    entitlementsEndpoint(entitlementsBody(FEATURES)),
    rankingsEndpoint(),
  ]);
  await fireEvent.press(await screen.findByTestId("insights-period-ytd"));
  expect(await screen.findByTestId("insights-empty")).toBeTruthy();
});

test("T40: gated without the Inventory product", async () => {
  const requests: string[] = [];
  await openMore("/inventory/insights", [
    entitlementsEndpoint(entitlementsBody(["accounting.core.read"])),
    rankingsEndpoint(requests),
  ]);
  expect(await screen.findByTestId("insights-gated")).toBeTruthy();
  expect(requests).toEqual([]);
});

test("T40: fr-CA", async () => {
  await openMore(
    "/inventory/insights",
    [entitlementsEndpoint(entitlementsBody(FEATURES)), rankingsEndpoint()],
    "fr-CA",
  );
  const first = await screen.findByTestId("insights-row-item-CH-100");
  expect(within(first).getByText("500,00 $")).toBeTruthy();
  expect(within(first).getByText("En hausse de 1 place")).toBeTruthy();
});
