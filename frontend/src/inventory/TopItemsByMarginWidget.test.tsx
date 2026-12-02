import { screen, within } from "@testing-library/react";

import { WidgetBody } from "@/dashboard/org/widgets";
import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

/**
 * H-09-T11 — the dashboard tile "Top 5 items by margin" (K-05 widget `top_items_by_margin`):
 * ranks with movement, margin $ and %, the month's total and the link; the 0 state renders a
 * sentence with $0.00, never a blank tile.
 */
const fm = testFormatMessage();

function data(body: Record<string, unknown>) {
  return { widget: "top_items_by_margin", as_of: "2026-11-30", computed_at: "", ...body };
}

const item = (
  rank: number,
  code: string,
  name: string,
  margin: string,
  pct: string,
  movement: number | null,
) => ({
  rank,
  movement,
  item: { code, name },
  margin,
  margin_pct: pct,
});

test("lists the top items by margin with the total and the link", async () => {
  const { container } = renderWithIntl(
    <WidgetBody
      org="acme"
      locale="en-CA"
      fm={fm}
      data={data({
        items: [
          item(1, "CH-100", "Oak dining chair", "19862.52", "41.2", 1),
          item(2, "TB-200", "Oak table", "14675.84", "36.8", -1),
          item(3, "SET-5", "Oak dining set", "8919.16", "28.4", null),
        ],
        count: 196,
        total_margin: "61204.80",
        href: "/o/acme/inventory/analytics/best-sellers?metric=margin",
      })}
    />,
  );
  const list = screen.getByRole("list", { name: "Top items by margin" });
  const rows = within(list).getAllByRole("listitem");
  expect(rows).toHaveLength(3);
  expect(rows[0]).toHaveTextContent("1. CH-100 Oak dining chair");
  expect(rows[0]).toHaveTextContent("Up 1");
  expect(rows[0]).toHaveTextContent("$19,862.52 · 41.2 %");
  expect(rows[1]).toHaveTextContent("Down 1");
  expect(rows[2]).toHaveTextContent("new");
  expect(screen.getByTestId("top-items-total")).toHaveTextContent(
    "Margin this month $61,204.80 · 196 items",
  );
  expect(screen.getByRole("link", { name: "View best sellers" })).toHaveAttribute(
    "href",
    "/o/acme/inventory/analytics/best-sellers?metric=margin",
  );
  await expectNoAxeViolations(container);
});

test("renders the 0 state with $0.00", () => {
  const { container } = renderWithIntl(
    <WidgetBody
      org="acme"
      locale="en-CA"
      fm={fm}
      data={data({ items: [], count: 0, total_margin: "0.00", href: "/o/acme/x" })}
    />,
  );
  expect(
    screen.getByText("No sales with a cost this month yet. Margin $0.00 · 0 items."),
  ).toBeInTheDocument();
  expect(screen.queryByRole("list")).not.toBeInTheDocument();
  expect(container.textContent).not.toBe("");
});
