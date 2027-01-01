import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../test/axe";
import {
  BarChart,
  chartTicks,
  formatAxisMoney,
  LineChart,
  type ChartCategory,
  type ChartLabels,
} from "./Chart";

/**
 * K-05-T08 — chart components: zero rendering rule (an empty chart's axis shows 0, never "—k"),
 * CAD axis format, table fallback with the exact amounts, at most two series with a legend.
 */
const months: ChartCategory[] = [
  { key: "06", label: "Jun" },
  { key: "07", label: "Jul" },
  { key: "08", label: "Aug" },
];
const labels: ChartLabels = {
  chart: "Cash in and out",
  showTable: "Show as table",
  showChart: "Show chart",
  category: "Month",
};

const axisLabels = (container: HTMLElement) =>
  [...container.querySelectorAll("[data-tick]")].map((t) => t.textContent);

describe("chart scale (K-05-T08)", () => {
  it("always includes zero and uses nice steps", () => {
    expect(chartTicks([1200, 18400, 9800])).toEqual([0, 5000, 10000, 15000, 20000]);
    expect(chartTicks([-1449.5, 5350])).toEqual([-2000, 0, 2000, 4000, 6000]);
    expect(chartTicks([-300, -100])).toEqual([-300, -200, -100, 0]);
  });

  it("an empty or all-zero series still has a real axis", () => {
    expect(chartTicks([])).toEqual([0, 1]);
    expect(chartTicks([0, 0, 0])).toEqual([0, 1]);
  });

  it("formats the axis in compact Canadian dollars", () => {
    expect([0, 1, 5000, 12500, 1_200_000, -2500].map((v) => formatAxisMoney(v, "en-CA"))).toEqual([
      "$0",
      "$1",
      "$5K",
      "$12.5K",
      "$1.2M",
      "-$2.5K",
    ]);
    expect(formatAxisMoney(5000, "fr-CA").replace(/\s/g, " ")).toBe("5 k $");
    expect(formatAxisMoney(-0, "en-CA")).toBe("$0");
  });
});

describe("BarChart (K-05-T08)", () => {
  it("an empty chart shows $0 on its axis, never a dash or a bare 'k'", () => {
    const { container } = render(
      <BarChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={[{ key: "in", label: "Money in", values: [] }]}
      />,
    );
    expect(axisLabels(container)).toEqual(["$0", "$1"]);
    expect(container.textContent).not.toMatch(/—|–k|-k|\bk\b/);
    expect(container.querySelectorAll("[data-bar]")).toHaveLength(0);
    expect(screen.getByRole("group", { name: "Cash in and out" })).toBeInTheDocument();
  });

  it("draws the second series in outline, and reads out the month in focus", async () => {
    const { container } = render(
      <BarChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={[
          { key: "in", label: "Money in", values: ["1250.00", "0", "900.5"] },
          { key: "out", label: "Money out", values: ["400", "300", "0"] },
        ]}
      />,
    );
    const looks = (key: string) => container.querySelector(`[data-series=${key}]`);
    expect(looks("in")).toHaveAttribute("data-look", "solid");
    expect(looks("out")).toHaveAttribute("data-look", "outline");
    expect(container.querySelector("[data-bar='in:07']")).toBeNull(); // zero: no bar
    expect(axisLabels(container)).toEqual(["$0", "$500", "$1K", "$1.5K"]);
    // it opens on the last month with a figure
    const readout = container.querySelector("[data-chart-legend]") as HTMLElement;
    expect(container.querySelector("[data-chart-focus]")).toHaveTextContent("Aug");
    expect(within(readout).getByText("$900.50")).toBeInTheDocument();
    const june = screen.getByRole("button", { name: "Jun: Money in $1,250.00, Money out $400.00" });
    expect(june).toHaveAttribute("aria-pressed", "false");
    await userEvent.hover(june);
    expect(june).toHaveAttribute("aria-pressed", "true");
    expect(container.querySelector("[data-chart-focus]")).toHaveTextContent("Jun");
    expect(within(readout).getByText("$400.00")).toBeInTheDocument();
  });

  it("hangs a negative bar under the zero line", () => {
    const { container } = render(
      <BarChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={[{ key: "net", label: "Net", values: ["100", "-100", "0"] }]}
      />,
    );
    const bar = (key: string) => container.querySelector(`[data-bar='net:${key}']`) as HTMLElement;
    expect(bar("06").style.bottom).toBe("50%");
    expect(bar("07")).toHaveAttribute("data-below", "true");
    expect(bar("07").style.bottom).toBe("0%");
  });

  it("needs no legend for one series", () => {
    const { container } = render(
      <BarChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={[{ key: "in", label: "Money in", values: ["1", "2", "3"] }]}
      />,
    );
    expect(container.querySelector("[data-chart-legend]")).toBeNull();
  });

  it("never cycles colours: a third series is left out with a warning", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const { container } = render(
      <BarChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={["a", "b", "c"].map((key) => ({ key, label: key, values: ["1", "2", "3"] }))}
      />,
    );
    expect(warn).toHaveBeenCalled();
    const drawn = [...container.querySelectorAll("[data-series]")];
    expect(new Set(drawn.map((bar) => bar.getAttribute("data-series"))).size).toBe(2);
    warn.mockRestore();
  });

  it("switches to a table of the exact amounts and back", async () => {
    render(
      <BarChart
        categories={months}
        locale="fr-CA"
        labels={labels}
        series={[{ key: "in", label: "Money in", values: ["1250.00"] }]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    const table = screen.getByRole("table", { name: "Cash in and out" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent?.replace(/\s/g, " "))).toEqual([
      "Jun1 250,00 $",
      "Jul0,00 $",
      "Aug0,00 $",
    ]);
    expect(screen.queryByRole("group")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Show chart" }));
    expect(screen.getByRole("group", { name: "Cash in and out" })).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    render(
      <BarChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={[{ key: "in", label: "Money in", values: ["1", "2", "3"] }]}
      />,
    );
    await expectNoAxeViolations();
  });
});

describe("LineChart (K-05-T08)", () => {
  it("draws a 2 px line with 8 px markers, below zero when negative", () => {
    const { container } = render(
      <LineChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={[{ key: "net", label: "Net cash", values: ["2300", "-1449.5", "0"] }]}
      />,
    );
    const line = container.querySelector("polyline") as SVGPolylineElement;
    expect(line).toHaveAttribute("stroke-width", "2");
    const points = container.querySelectorAll("circle");
    expect(points).toHaveLength(3);
    expect(points[0]).toHaveAttribute("r", "4");
    const zeroY = Number(
      container.querySelector("[data-tick='0'] line")?.getAttribute("y1") ?? "NaN",
    );
    expect(Number(points[1]?.getAttribute("cy"))).toBeGreaterThan(zeroY);
    expect(Number(points[2]?.getAttribute("cy"))).toBe(zeroY);
    expect(points[1]?.querySelector("title")).toHaveTextContent("Net cash, Jul: -$1,449.50");
  });

  it("an empty line chart shows $0, never '—k'", () => {
    const { container } = render(
      <LineChart
        categories={months}
        locale="en-CA"
        labels={labels}
        series={[{ key: "net", label: "Net cash", values: [] }]}
      />,
    );
    expect(axisLabels(container)).toEqual(["$0", "$1"]);
  });
});
