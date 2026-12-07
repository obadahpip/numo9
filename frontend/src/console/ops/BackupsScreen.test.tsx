import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { Backups } from "./api";
import { BackupsScreen } from "./BackupsScreen";

/**
 * S-05-T09 — Operations › Backups & restores. Acceptance "shows last backup/drill status": the
 * traffic light with its reasons, last backup, PITR window, next run, last verification and last
 * drill (duration), retention tiers and recent runs.
 */

const run = (kind: Backups["recent_runs"][number]["kind"], finished: string, minutes = 20) => ({
  kind,
  succeeded: true,
  started_at: finished,
  finished_at: finished,
  duration_seconds: minutes * 60,
  size_bytes: 0,
  detail: "",
});

const HEALTHY: Backups = {
  generated_at: "2027-03-10T12:00:00Z",
  status: "green",
  reasons: [],
  last_backup: run("diff", "2027-03-10T02:35:00Z"),
  last_full: run("full", "2027-03-07T02:55:00Z"),
  last_documents: run("documents", "2027-03-10T03:30:00Z"),
  last_verify: run("verify", "2027-03-10T05:45:00Z"),
  last_drill: { ...run("drill", "2027-02-10T15:00:00Z", 38), detail: "0.00 — all 2 organisations" },
  pitr_window: { start: "2027-02-28T02:55:00Z", end: "2027-03-10T02:35:00Z", continuous: true },
  next_runs: [
    { kind: "diff", at: "2027-03-11T02:15:00Z" },
    { kind: "documents", at: "2027-03-11T03:15:00Z" },
  ],
  retention: [
    { tier: "daily", keep: "35 days" },
    { tier: "weekly_full", keep: "5 weeks" },
    { tier: "monthly", keep: "13 months" },
    { tier: "yearly", keep: "7 years (object lock)" },
  ],
  recent_runs: [
    run("verify", "2027-03-10T05:45:00Z", 25),
    { ...run("drill", "2027-02-10T15:00:00Z", 38), detail: "0.00 — all 2 organisations" },
  ],
};

function serve(body: Backups | null, status = 200) {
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

it("shows last backup, PITR window, next run, verification, drill, retention and runs", async () => {
  serve(HEALTHY);
  const { container } = renderWithIntl(<BackupsScreen />);
  await screen.findByRole("heading", { name: "Backups & restores", level: 1 });

  expect(screen.getByRole("region", { name: "Backups are healthy" })).toHaveAttribute(
    "data-status",
    "green",
  );
  const tile = (name: string) => container.querySelector(`[data-tile="${name}"]`)!;
  expect(tile("last-backup")).toHaveTextContent("Differential database backup ·");
  expect(tile("last-backup")).toHaveTextContent("Succeeded");
  expect(tile("pitr")).toHaveTextContent("to now (continuous)");
  expect(tile("next")).toHaveTextContent("Differential database backup ·");
  expect(tile("verify")).toHaveTextContent("Backup verification ·");
  expect(tile("drill")).toHaveTextContent("Restore drill ·");
  expect(tile("drill")).toHaveTextContent("Took 38 minutes");
  const retention = screen.getByRole("region", { name: "Retention" });
  expect(within(retention).getAllByRole("listitem")).toHaveLength(4);
  expect(retention).toHaveTextContent("7 years, locked against deletion (CRA requires 6)");
  const runs = screen.getByRole("region", { name: "Recent runs" });
  expect(within(runs).getAllByRole("row")).toHaveLength(3);
  expect(runs).toHaveTextContent("0.00 — all 2 organisations");
  await expectNoAxeViolations(container);
});

it("explains a red status and an empty history", async () => {
  serve({
    ...HEALTHY,
    status: "red",
    reasons: ["database.failed", "drill.never", "verify.stale"],
    last_drill: null,
    recent_runs: [],
  });
  renderWithIntl(<BackupsScreen />);
  const status = await screen.findByRole("region", { name: "Backups are failing" });
  expect(status).toHaveTextContent("The last database backup failed.");
  expect(status).toHaveTextContent("No restore drill has been recorded yet.");
  expect(status).toHaveTextContent("No successful backup verification for more than 48 hours.");
  expect(document.querySelector('[data-tile="drill"]')).toHaveTextContent("None yet");
  expect(screen.getByText("No backup run has been reported yet.")).toBeInTheDocument();
});

it("shows an error with a retry", async () => {
  serve(null, 500);
  renderWithIntl(<BackupsScreen />);
  expect(await screen.findByText("We couldn't load the backup status")).toBeInTheDocument();
  serve(HEALTHY);
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("region", { name: "Backups are healthy" })).toBeInTheDocument();
});
