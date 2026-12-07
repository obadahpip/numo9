import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { Monitoring } from "./api";
import { MonitoringScreen } from "./MonitoringScreen";

/**
 * S-04-T12 — Operations › Monitoring. Acceptance "page shows live status": the tiles show the
 * API's figures with a worded traffic light, each open alert names metric, threshold, duration and
 * its runbook link, incidents are listed; Prometheus down → tiles "Unknown" with a notice.
 */

const INCIDENT = {
  id: "f1",
  alertname: "NUMO9ReportLatencyHigh",
  severity: "warning",
  service: "api",
  status: "firing" as const,
  summary: "Report runs p95 above 3 s",
  metric: "report-run request duration p95",
  threshold: "> 3 s",
  duration: "15m",
  runbook: "RB-05",
  runbook_url: "https://github.com/obadahpip/numo9/blob/main/docs/operations/alerts.md#rb-05",
  started_at: "2026-12-07T14:00:00Z",
  ended_at: null,
  notifications: 2,
};

const tile = (
  key: Monitoring["tiles"][number]["key"],
  value: number | null,
  target: number,
  unit: "ratio" | "seconds",
  better: "higher" | "lower",
  state: "ok" | "breach" | "unknown",
) => ({ key, value, target, unit, better, state });

const LIVE: Monitoring = {
  generated_at: "2026-12-07T15:00:00Z",
  prometheus: { configured: true, reachable: true },
  tiles: [
    tile("availability", 0.9991, 0.995, "ratio", "higher", "ok"),
    tile("error_rate", 0.002, 0.01, "ratio", "lower", "ok"),
    tile("api_p95", 0.42, 0.8, "seconds", "lower", "ok"),
    tile("report_p95", 3.4, 3, "seconds", "lower", "breach"),
    tile("dashboard_p95", null, 1.5, "seconds", "lower", "unknown"),
    tile("queue_lag", 4, 60, "seconds", "lower", "ok"),
  ],
  alerts: [INCIDENT],
  incidents: [
    INCIDENT,
    {
      ...INCIDENT,
      id: "f0",
      alertname: "NUMO9QueueLagHigh",
      summary: "Jobs waiting more than 60 s",
      status: "resolved",
      ended_at: "2026-12-06T10:30:00Z",
    },
  ],
  top_errors: [{ view: "report-run", count: 4 }],
  latency: [
    { t: "2026-12-07T14:00:00Z", value: 0.4 },
    { t: "2026-12-07T14:15:00Z", value: 0.45 },
  ],
};

function serve(body: Monitoring | null, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () =>
      body === null
        ? new Response("{}", { status })
        : new Response(JSON.stringify(body), {
            status,
            headers: { "Content-Type": "application/json" },
          }),
    ),
  );
}

afterEach(() => vi.unstubAllGlobals());

it("shows the live status tiles, open alerts with their runbook, errors and incidents", async () => {
  serve(LIVE);
  const { container } = renderWithIntl(<MonitoringScreen />);
  await screen.findByRole("heading", { name: "Monitoring", level: 1 });

  const report = container.querySelector('[data-tile="report_p95"]')!;
  expect(report).toHaveAttribute("data-state", "breach");
  expect(report).toHaveTextContent("Report runs (p95)");
  expect(report.querySelector("[data-tile-value]")).toHaveTextContent("3.4 s");
  expect(report).toHaveTextContent("Off target");
  expect(report).toHaveTextContent("Target under 3 s");
  const availability = container.querySelector('[data-tile="availability"]')!;
  expect(availability).toHaveTextContent("99.91 %");
  expect(availability).toHaveTextContent("On target");
  expect(availability).toHaveTextContent("Target at least 99.5 %");
  const dashboard = container.querySelector('[data-tile="dashboard_p95"]')!;
  expect(dashboard.querySelector("[data-tile-value]")).toHaveTextContent("—");
  expect(dashboard).toHaveTextContent("Unknown");

  const alerts = screen.getByRole("region", { name: "Open alerts" });
  const alert = within(alerts).getByRole("listitem");
  expect(alert).toHaveTextContent("Warning · Report runs p95 above 3 s");
  expect(alert).toHaveTextContent("report-run request duration p95 > 3 s for 15m");
  expect(within(alert).getByRole("link", { name: "Runbook RB-05" })).toHaveAttribute(
    "href",
    INCIDENT.runbook_url,
  );

  const errors = screen.getByRole("region", { name: "Top errors (last hour)" });
  expect(within(errors).getByRole("cell", { name: "report-run" })).toBeInTheDocument();
  expect(
    screen.getByRole("img", { name: "API response time p95 every 15 minutes, last 24 hours" }),
  ).toBeInTheDocument();

  const incidents = screen.getByRole("region", { name: "Incidents" });
  const rows = within(incidents).getAllByRole("row");
  expect(rows).toHaveLength(3); // header + 2
  expect(rows[2]).toHaveTextContent("NUMO9QueueLagHigh");
  expect(rows[2]).toHaveTextContent("Resolved");
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("says so when the metrics server is down, and still lists alerts", async () => {
  serve({
    ...LIVE,
    prometheus: { configured: true, reachable: false },
    tiles: LIVE.tiles.map((t) => ({ ...t, value: null, state: "unknown" as const })),
    top_errors: [],
    latency: [],
  });
  const { container } = renderWithIntl(<MonitoringScreen />);
  expect(await screen.findByRole("status")).toHaveTextContent(
    "The metrics server can't be reached",
  );
  expect(container.querySelectorAll('[data-state="unknown"]')).toHaveLength(6);
  expect(screen.getByText("No server errors in the last hour.")).toBeInTheDocument();
  expect(screen.getByText("No latency data.")).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Open alerts" })).toHaveTextContent(
    "Report runs p95 above 3 s",
  );
});

it("shows an error with a retry when the API fails", async () => {
  serve(null, 500);
  renderWithIntl(<MonitoringScreen />);
  expect(await screen.findByText("We couldn't load the production status")).toBeInTheDocument();
  serve({ ...LIVE, alerts: [], incidents: [] });
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("No alert is firing.")).toBeInTheDocument();
  expect(screen.getByText("No incident recorded yet.")).toBeInTheDocument();
});
