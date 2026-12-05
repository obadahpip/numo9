import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { useFormatMessage } from "@/i18n";
import { renderWithIntl } from "@/test/intl";

import { WidgetBody } from "../dashboard/org/widgets";
import { kpiGrid, kpiRow } from "./fixtures";
import { KpiDashboard } from "./KpiDashboard";

/**
 * FN-05-T13 — the Finance KPI section reuses the H-13 tiles: the group switch offers Finance, its
 * tiles render by section (Leverage / Debt service / Credit terms) with units and the "Default
 * formula" badge, n/a tiles say why; the K-05 widget "Finance KPIs" renders with the same body
 * and its zero state.
 */
afterEach(() => vi.unstubAllGlobals());

const INVENTORY = kpiGrid().group;
const FINANCE = {
  code: "finance",
  label: "Finance",
  sections: [
    { code: "leverage", label: "Leverage" },
    { code: "debt_service", label: "Debt service" },
    { code: "credit_terms", label: "Credit terms" },
  ],
};
const formula = (key: string, expression: string) => ({
  ...kpiRow().formula!,
  key,
  expression,
});
const financeGrid = kpiGrid({
  group: FINANCE,
  groups: [INVENTORY, FINANCE],
  kpis: [
    kpiRow({
      key: "kpi.finance.debt_to_equity",
      name: "Debt-to-equity",
      section: "leverage",
      unit: "ratio",
      decimals: 2,
      direction: "lower_better",
      value: "1.42",
      compare: { value: "1.50", reason: null, message: "", action: null },
      change: "-0.08",
      status: null,
      status_label: "",
      threshold: null,
      formula: formula("kpi.finance.debt_to_equity", "TD / E"),
    }),
    kpiRow({
      key: "kpi.finance.dscr",
      name: "Debt-service coverage",
      section: "debt_service",
      unit: "ratio",
      decimals: 2,
      value: null,
      reason: "kpis.division_by_zero",
      message: "Can't be calculated: debt service is 0.",
      compare: null,
      change: null,
      status: null,
      status_label: "",
      threshold: null,
      formula: formula("kpi.finance.dscr", "EB / DS"),
    }),
    kpiRow({
      key: "kpi.finance.discounts_captured_pct",
      name: "Discounts captured",
      section: "credit_terms",
      value: "75.7",
      formula: formula("kpi.finance.discounts_captured_pct", "DC / DA * 100"),
    }),
  ],
});

test("the finance group renders its sections with the H-13 tiles", async () => {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        return {
          body: url.includes("group=finance")
            ? financeGrid
            : kpiGrid({ groups: [INVENTORY, FINANCE] }),
        };
      }),
    ),
  );
  renderWithIntl(<KpiDashboard org="acme" />);
  const select = await screen.findByRole("combobox", { name: /Group|KPI group/ });
  await userEvent.selectOptions(select, "finance");
  expect(await screen.findByRole("heading", { name: "Leverage" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Debt service" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Credit terms" })).toBeInTheDocument();
  expect(screen.getByText("Debt-to-equity")).toBeInTheDocument();
  expect(screen.getByText("Can't be calculated: debt service is 0.")).toBeInTheDocument();
  expect(screen.getAllByText("Default formula").length).toBeGreaterThan(0);
  expect(urls.some((u) => u.includes("group=finance"))).toBe(true);
});

function Widget({ data }: { data: Record<string, unknown> }) {
  const fm = useFormatMessage();
  return (
    <WidgetBody
      org="acme"
      data={{ widget: "finance_kpis", ...data } as never}
      locale="en-CA"
      fm={fm}
    />
  );
}

test("the Finance KPIs widget and its zero state", () => {
  const { rerender } = renderWithIntl(
    <Widget data={{ kpis: financeGrid.kpis, href: "/o/acme/reports/kpis?group=finance" }} />,
  );
  const list = screen.getByRole("list");
  expect(within(list).getByText("Debt-to-equity")).toBeInTheDocument();
  expect(within(list).getByText("Discounts captured")).toBeInTheDocument();
  expect(screen.getByRole("link")).toHaveAttribute("href", "/o/acme/reports/kpis?group=finance");
  rerender(<Widget data={{ kpis: [] }} />);
  expect(document.querySelector("[data-widget-empty]")).not.toBeNull();
});
