import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { PrincipalInterestChart, VIEW_KEY, byYear } from "./PrincipalInterestChart";
import { apiLines } from "./scheduleFixtures";

/**
 * FN-02-T16 — principal vs interest chart with its table alternative: the table holds the same
 * numbers as the chart's data (by year, and by payment), both views pass axe, the switch is
 * remembered, the keyboard moves the chart's readout.
 */
const lines = apiLines("car_loan");

beforeEach(() => window.localStorage.clear());

it("draws the chart with a legend (pattern and label) and passes axe", async () => {
  const { container } = renderWithIntl(<PrincipalInterestChart lines={lines} currency="CAD" />);
  const chart = screen.getByTestId("principal-interest-chart");
  expect(chart).toHaveAccessibleName(/each of the 60 payments/);
  expect(container.querySelectorAll("path")).toHaveLength(2);
  const legend = screen.getByRole("list", { name: "Legend" });
  expect(within(legend).getByText("Principal")).toBeInTheDocument();
  expect(within(legend).getByText("Interest")).toBeInTheDocument();
  expect(screen.getByTestId("chart-readout")).toHaveTextContent(
    "Payment 1 · 1 Dec 2026: interest $203.88, principal $489.00, balance after $34,511.00",
  );
  await expectNoAxeViolations(container);
});

it("moves between payments with the keyboard", () => {
  renderWithIntl(<PrincipalInterestChart lines={lines} currency="CAD" />);
  const chart = screen.getByTestId("principal-interest-chart");
  fireEvent.keyDown(chart, { key: "ArrowRight" });
  expect(screen.getByTestId("chart-readout")).toHaveTextContent("Payment 2 ·");
  fireEvent.keyDown(chart, { key: "End" });
  expect(screen.getByTestId("chart-readout")).toHaveTextContent(
    /Payment 60 · .*interest \$4\.01, principal \$688\.63, balance after \$0\.00/,
  );
  fireEvent.keyDown(chart, { key: "Home" });
  expect(screen.getByTestId("chart-readout")).toHaveTextContent("Payment 1 ·");
});

it("the table alternative has the same numbers, by year and by payment, and passes axe", async () => {
  const user = userEvent.setup();
  const { container } = renderWithIntl(<PrincipalInterestChart lines={lines} currency="CAD" />);
  await user.click(screen.getByRole("radio", { name: "Table" }));
  const table = screen.getByRole("table", { name: "Interest and principal by year" });
  const rows = within(table).getAllByRole("row").slice(1);
  const years = byYear(lines);
  expect(rows).toHaveLength(years.length);
  // the totals of the table are the schedule's totals
  expect(years.reduce((s, r) => s + r.interest, 0)).toBe(657256);
  expect(years.reduce((s, r) => s + r.principal, 0)).toBe(3500000);
  expect(years.reduce((s, r) => s + r.payments, 0)).toBe(60);
  expect(rows[0]).toHaveTextContent("2026");
  expect(rows[0]).toHaveTextContent("$203.88");
  expect(rows[0]).toHaveTextContent("$489.00");
  await user.click(screen.getByText("Show every payment"));
  const perPayment = screen.getByRole("table", { name: "Interest and principal by payment" });
  expect(within(perPayment).getAllByRole("row")).toHaveLength(61);
  await expectNoAxeViolations(container);
  expect(window.localStorage.getItem(VIEW_KEY)).toBe("table");
});

it("remembers the chosen view", () => {
  window.localStorage.setItem(VIEW_KEY, "table");
  renderWithIntl(<PrincipalInterestChart lines={lines} currency="CAD" />);
  expect(screen.getByRole("table", { name: "Interest and principal by year" })).toBeInTheDocument();
  expect(screen.getByRole("radio", { name: "Table" })).toHaveAttribute("aria-checked", "true");
});
