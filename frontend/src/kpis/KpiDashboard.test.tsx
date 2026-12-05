import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { costMapping, kpiGrid, kpiRow } from "./fixtures";
import { KpiDashboard } from "./KpiDashboard";

/**
 * H-13-T09 — the KPI dashboard: tiles grouped by section with value + unit, change vs the compare
 * period (points for %), threshold chip in words, "Default formula" badge, n/a with the reason and
 * "Map cost accounts"; the drawer with formula, trend table, inputs and the threshold editor; the
 * period and compare controls drive the API; exports carry the parameters; a 402 shows the locked
 * panel.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(
  handler?: (url: string, init?: RequestInit) => { status?: number; body: unknown } | undefined,
) {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        urls.push(`${init?.method ?? "GET"} ${url}`);
        const custom = handler?.(url, init);
        if (custom) return custom;
        if (url.includes("/detail"))
          return {
            body: kpiGrid({
              kpis: [
                kpiRow({
                  compare_inputs: [
                    {
                      name: "R",
                      source: "revenue",
                      label: "Revenue",
                      unit: "CAD",
                      value: "231040.00",
                      href: null,
                    },
                    {
                      name: "C",
                      source: "cogs",
                      label: "Cost of sales",
                      unit: "CAD",
                      value: "147170.00",
                      href: null,
                    },
                  ],
                }),
              ],
            }),
          };
        if (url.includes("/cost-accounts")) return { body: costMapping() };
        return { body: kpiGrid() };
      }),
    ),
  );
  return urls;
}

it("shows tiles by section with values, changes, status words, badges and n/a reasons", async () => {
  const urls = serve();
  const { container } = renderWithIntl(<KpiDashboard org="acme" />);
  expect(await screen.findByRole("heading", { name: "Profitability" })).toBeInTheDocument();
  expect(urls[0]).toContain(
    "/api/v1/o/acme/analytics/kpis?group=inventory&preset=this_quarter&compare=previous&trend=6",
  );
  const margin = container.querySelector<HTMLElement>(
    '[data-kpi="kpi.inventory.gross_margin_pct"]',
  )!;
  expect(within(margin).getByText("38.4 %")).toBeInTheDocument();
  expect(within(margin).getByText("▲ 2.1 pts vs 36.3 %")).toBeInTheDocument();
  expect(margin.querySelector("[data-kpi-status]")).toHaveTextContent(
    "On target: target 35.0 %, alert 30.0 % or below",
  );
  expect(within(margin).getByText("Default formula")).toBeInTheDocument();
  const dio = container.querySelector<HTMLElement>('[data-kpi="kpi.inventory.dio"]')!;
  expect(within(dio).getByText("54.5 days")).toBeInTheDocument();
  expect(within(dio).getByText("▼ 3.1 days vs 57.6 days")).toBeInTheDocument();
  expect(dio.querySelector("[data-kpi-status]")).toHaveTextContent(
    "Watch: target 50.0 days, alert 60.0 days or above",
  );
  const breakEven = container.querySelector<HTMLElement>(
    '[data-kpi="kpi.inventory.break_even_units"]',
  )!;
  expect(within(breakEven).getByText("n/a")).toBeInTheDocument();
  expect(within(breakEven).getByText("Fixed-cost accounts aren't mapped yet.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Export the KPIs as PDF" })).toHaveAttribute(
    "href",
    "/api/v1/o/acme/analytics/kpis/export?group=inventory&preset=this_quarter&compare=previous&type=pdf",
  );
  await userEvent.click(within(breakEven).getByRole("button", { name: "Map cost accounts" }));
  expect(await screen.findByRole("dialog", { name: "Cost accounts" })).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("changes period and compare, and opens the details with inputs and a threshold editor", async () => {
  const urls = serve((url, init) =>
    init?.method === "PUT"
      ? {
          status: 400,
          body: {
            code: "kpis.threshold.invalid",
            field: "alert",
            detail: "The alert level must be below the target when higher is better.",
          },
        }
      : undefined,
  );
  renderWithIntl(<KpiDashboard org="acme" />);
  await screen.findByRole("heading", { name: "Profitability" });
  await userEvent.selectOptions(screen.getByLabelText("Period"), "last_month");
  await userEvent.selectOptions(screen.getByLabelText("Compare with"), "prior_year");
  await waitFor(() => expect(urls.at(-1)).toContain("preset=last_month&compare=prior_year"));
  await userEvent.click(screen.getByRole("button", { name: "Gross margin: details" }));
  const drawer = await screen.findByRole("dialog", { name: "Gross margin" });
  expect(within(drawer).getByText("(R - C) / R * 100")).toBeInTheDocument();
  await waitFor(() => expect(within(drawer).getByText("231040.00")).toBeInTheDocument());
  expect(within(drawer).getByRole("link", { name: "Revenue" })).toHaveAttribute(
    "href",
    "/o/acme/reports/profit-and-loss",
  );
  const alert = within(drawer).getByLabelText("Alert level");
  await userEvent.clear(alert);
  await userEvent.type(alert, "40");
  await userEvent.click(within(drawer).getByRole("button", { name: "Save threshold" }));
  expect(
    await within(drawer).findByText(
      "The alert level must be below the target when higher is better.",
    ),
  ).toBeInTheDocument();
  expect(alert).toHaveAttribute("aria-invalid", "true");
  expect(urls).toContain(
    "PUT /api/v1/o/acme/analytics/kpis/kpi.inventory.gross_margin_pct/threshold",
  );
});

it("shows the locked panel on a 402", async () => {
  serve(() => ({
    status: 402,
    body: {
      code: "entitlement.feature_not_in_package",
      detail: "…",
      feature: "inventory.analytics.read",
      product: "inventory",
      product_name: "Inventory",
      packages: [{ code: "complete", name: "Complete" }],
    },
  }));
  renderWithIntl(<KpiDashboard org="acme" />);
  expect(
    await screen.findByText(/Inventory isn't in this organisation's package/),
  ).toBeInTheDocument();
});
