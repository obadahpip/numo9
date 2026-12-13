import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { resetCsrfToken } from "@/auth/client";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { Dashboard, QueueRow } from "./api";
import { SupportScreen } from "./SupportScreen";

/** T-05H-T09 — Console › Support: breaching ticket red, KPIs shown, filters, J/K/A keys. */
const clock = (state: string) => ({
  due: "2026-11-09T21:00:00Z",
  state,
  remaining_hours: null,
  business_hours: true,
});
export const queueRow = (overrides: Partial<QueueRow> = {}): QueueRow => ({
  id: "t-1",
  number: 41,
  source: "in_app",
  kind: "defect",
  severity: "sev-2",
  module: "payroll",
  title: "Pay run button does nothing",
  status: "received",
  organisation: { id: "o-1", name: "Maple Bakery Inc." },
  github_number: 7,
  github_url: "https://github.com/numo9/numo9/issues/7",
  sync_state: "synced",
  has_screenshot: false,
  reported_at: "2026-11-06T21:00:00Z",
  acknowledged_at: null,
  resolved_at: null,
  sla: {
    state: "breached",
    acknowledge_by: "2026-11-09T21:00:00Z",
    workaround_by: null,
    resolve_by: "2026-11-13T21:00:00Z",
    clocks: { acknowledge: clock("breached") as never },
    holidays_checked: true,
  },
  ...overrides,
});
export const dashboard: Dashboard = {
  since: "2026-10-21T00:00:00Z",
  generated_at: "2026-11-20T17:00:00Z",
  received: 3,
  open: 2,
  open_by_severity: { "sev-1": 1, "sev-2": 1, "sev-3": 0, "sev-4": 0 },
  breached: 1,
  at_risk: 1,
  acknowledge: { due: 3, on_time: 2, compliance: 0.6667, median_business_hours: 1.5 },
  resolve: { due: 1, on_time: 1, compliance: 1, median_business_hours: 16 },
  by_module: [{ module: "payroll", count: 2 }],
};

afterEach(() => {
  vi.unstubAllGlobals();
  resetCsrfToken();
});

function serve(rows: QueueRow[], seen: string[] = []) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.push(`${init?.method ?? "GET"} ${url}`);
        if (url.endsWith("/platform/me"))
          return {
            body: {
              id: "u",
              name: "On-call",
              email: "o@x",
              permissions: ["platform.support.view", "platform.support.manage"],
            },
          };
        if (url.includes("/dashboard")) return { body: dashboard };
        if (url.includes("/integrity"))
          return {
            body: {
              run: 3,
              started_at: "2026-11-20T09:17:00Z",
              finished_at: "2026-11-20T09:20:00Z",
              organisations: 2,
              failures: 1,
              summary: {},
              failing: [
                {
                  org: "o-1",
                  org_name: "Maple Bakery Inc.",
                  check: "loan_schedule",
                  status: "failed",
                  difference: "0.01",
                  details: [],
                },
              ],
            },
          };
        if (url.endsWith("/acknowledge"))
          return { body: { ...rows[0], acknowledged_at: "2026-11-20T17:00:00Z" } };
        return { body: { requests: rows } };
      }),
    ),
  );
}

const render = () =>
  renderWithIntl(
    <ConsoleFrame current="/console/support">
      <SupportScreen />
    </ConsoleFrame>,
  );

it("shows a breaching ticket in red with its state written, and the KPIs", async () => {
  serve([
    queueRow(),
    queueRow({
      id: "t-2",
      number: 42,
      title: "Label typo",
      severity: "sev-4",
      sla: { ...queueRow().sla, state: "at_risk" },
    }),
  ]);
  const { container } = render();
  const table = await screen.findByTestId("support-queue");
  const [, first, second] = within(table).getAllByRole("row");
  expect(first).toHaveAttribute("data-sla", "breached");
  expect(first?.className).toContain("bg-surface-danger-subtle");
  expect(within(first!).getByText("Breached")).toBeInTheDocument();
  expect(second?.className).toContain("bg-surface-warning-subtle");
  const kpis = screen.getByTestId("kpis");
  expect(within(kpis).getByText("Acknowledged on time").nextSibling).toHaveTextContent("66.7 %");
  expect(within(kpis).getByText("2 of 3")).toBeInTheDocument();
  expect(within(kpis).getByText("1.5 business h")).toBeInTheDocument();
  expect(within(kpis).getByText("SLA breached").nextSibling).toHaveTextContent("1");
  const checks = screen.getByTestId("integrity");
  expect(within(checks).getByRole("alert")).toHaveTextContent("1 verification fails");
  expect(within(checks).getByText("Loan liability = schedule")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("filters by SLA state and acknowledges with the keyboard", async () => {
  const seen: string[] = [];
  serve([queueRow()], seen);
  render();
  await screen.findByTestId("support-queue");
  await userEvent.selectOptions(screen.getByLabelText("SLA"), "breached");
  await waitFor(() => expect(seen.some((s) => s.includes("state=breached"))).toBe(true));
  await userEvent.click(screen.getByText("Pay run button does nothing"));
  await userEvent.keyboard("a");
  await waitFor(() =>
    expect(seen).toContain("POST /api/v1/platform/support/requests/t-1/acknowledge"),
  );
  expect(await screen.findByText("Ticket #41 acknowledged.")).toBeInTheDocument();
});
