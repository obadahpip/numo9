import { screen, within } from "@testing-library/react";

import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { kpiRow } from "./fixtures";
import { ManagementKpisBody } from "./ManagementKpisWidget";

/** H-13-T10 — the K-05 widget body: KPIs with units, status words, n/a reasons and the link. */
it("renders the KPIs with their status and the link", async () => {
  const fm = testFormatMessage();
  const { container } = renderWithIntl(
    <ManagementKpisBody
      fm={fm}
      locale="en-CA"
      data={{
        href: "/o/acme/reports/kpis?group=inventory&preset=this_month",
        kpis: [
          kpiRow(),
          kpiRow({
            key: "kpi.inventory.dio",
            name: "Days inventory outstanding",
            unit: "days",
            value: "15.2",
            status: "alert",
          }),
          kpiRow({
            key: "kpi.inventory.break_even_units",
            name: "Break-even units",
            unit: "units",
            decimals: 0,
            value: null,
            status: null,
            message: "Fixed-cost accounts aren't mapped yet.",
          }),
        ],
      }}
    />,
  );
  const list = screen.getByRole("list", { name: "Management KPIs" });
  const items = within(list).getAllByRole("listitem");
  expect(items[0]).toHaveTextContent("Gross margin38.4 %On target");
  expect(items[1]).toHaveTextContent("Days inventory outstanding15.2 daysAlert");
  expect(items[2]).toHaveTextContent("Break-even unitsFixed-cost accounts aren't mapped yet.n/a");
  expect(screen.getByRole("link", { name: "Open Management KPIs" })).toHaveAttribute(
    "href",
    "/o/acme/reports/kpis?group=inventory&preset=this_month",
  );
  await expectNoAxeViolations(container);
});

it("says what to do without KPIs", () => {
  renderWithIntl(
    <ManagementKpisBody fm={testFormatMessage()} locale="en-CA" data={{ kpis: [] }} />,
  );
  expect(
    screen.getByText("No KPIs to show. Choose KPIs in the widget settings."),
  ).toBeInTheDocument();
});
