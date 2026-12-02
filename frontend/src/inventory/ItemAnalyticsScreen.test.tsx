import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { ItemAnalytics } from "./analyticsApi";
import { ItemAnalyticsScreen, sparkPoints } from "./ItemAnalyticsScreen";
import { ItemTabs } from "./StockCard";

/** H-09-T10 — the item's Analytics tab: ranks with movement and ABC class, the 12-month
 * revenue sparkline with its table, "Not sold" / no-cost states, the tab link. */
const ORG = "acme";
const ITEM = "0b9e6d5c-1f0a-4c1e-9d55-3f8f6b1d2a10";
const months = [
  "2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05",
  "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11",
]; // prettier-ignore

function analytics(over: Partial<ItemAnalytics> = {}): ItemAnalytics {
  return {
    item: { id: ITEM, code: "CH-100", name: "Oak dining chair" },
    period: { from: "2026-09-03", to: "2026-12-01" },
    has_cost: true,
    abc: "A",
    ranks: {
      revenue: { rank: 1, of: 214, movement: 2, previous_rank: 3, value: "16500.00" },
      qty: { rank: 3, of: 214, movement: 0, previous_rank: 3, value: "402" },
      margin: { rank: 1, of: 196, movement: -1, previous_rank: 0, value: "6800.00" },
    },
    trend: months.map((month, i) => ({
      month,
      qty: String(10 + i),
      revenue: (1000 * (i + 1)).toFixed(2),
      margin: (400 * (i + 1)).toFixed(2),
    })),
    as_of: "2026-12-02T07:10:00Z",
    updated_at: null,
    rows: 0,
    duration_ms: 0,
    ...over,
  };
}

function serve(body: ItemAnalytics) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.includes("/analytics")
          ? { body }
          : { body: { id: ITEM, code: "CH-100", name: "Oak dining chair", type: "tracked" } },
      ),
    ),
  );
}

describe("ItemAnalyticsScreen (H-09-T10)", () => {
  it("shows the ranks, the sparkline and its table", async () => {
    serve(analytics());
    const user = userEvent.setup();
    const { container } = renderWithIntl(<ItemAnalyticsScreen org={ORG} id={ITEM} />);
    expect(await screen.findByText("#1 of 214")).toBeInTheDocument();
    expect(screen.getByText("#3 of 214")).toBeInTheDocument();
    expect(screen.getByText("#1 of 196")).toBeInTheDocument();
    expect(screen.getByText("Up 2")).toBeInTheDocument();
    expect(screen.getByText("Down 1")).toBeInTheDocument();
    expect(screen.getByLabelText("Class A")).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Revenue per month, last 12 months" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("trend-last")).toHaveTextContent("$12,000.00");
    const tab = screen.getByRole("link", { name: "Analytics" });
    expect(tab).toHaveAttribute("aria-current", "page");
    expect(tab).toHaveAttribute("href", `/o/${ORG}/inventory/items/${ITEM}/analytics`);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("CH-100 Oak dining chair");
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: "Show as table" }));
    const table = screen.getByTestId("trend-table");
    expect(within(table).getAllByRole("row")).toHaveLength(13);
    expect(within(table).getByText("$12,000.00")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show as chart" }));
    expect(
      screen.getByRole("img", { name: "Revenue per month, last 12 months" }),
    ).toBeInTheDocument();
  });

  it("says when the item wasn't sold and when it carries no cost", async () => {
    const zero = analytics({
      has_cost: false,
      abc: "",
      ranks: {
        revenue: { rank: null, of: 12, movement: null, previous_rank: null, value: null },
        qty: { rank: null, of: 12, movement: null, previous_rank: null, value: null },
        margin: { rank: null, of: 9, movement: null, previous_rank: null, value: null },
      },
      trend: months.map((month) => ({ month, qty: "0", revenue: "0.00", margin: null })),
    });
    serve(zero);
    renderWithIntl(<ItemAnalyticsScreen org={ORG} id={ITEM} />);
    expect(
      await screen.findByText("This item hasn't been sold in the last 12 months."),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Not sold")).toHaveLength(2);
    expect(screen.getByText("n/a")).toBeInTheDocument(); // margin rank without cost
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("puts the Analytics tab beside Details and Stock only when allowed", () => {
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: {} }))));
    const { rerender } = renderWithIntl(
      <ItemTabs org={ORG} item={ITEM} current="details" stock={false} />,
    );
    expect(screen.queryByRole("link", { name: "Analytics" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Stock" })).not.toBeInTheDocument();
    rerender(<ItemTabs org={ORG} item={ITEM} current="details" analytics />);
    expect(screen.getByRole("link", { name: "Analytics" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Stock" })).toBeInTheDocument();
  });

  it("sparkline points are numbers", () => {
    expect(sparkPoints(analytics().trend).at(-1)).toEqual({ month: "2026-11", revenue: 12000 });
  });
});
