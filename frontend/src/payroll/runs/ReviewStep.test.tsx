import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { RUN_ID, submittedRun } from "./fixtures";
import { PayRunWizardScreen } from "./PayRunWizardScreen";
import { calculatedRun, reviewGrid, variance } from "./reviewFixtures";
import { runUrl, type PayRunSummary, type RunGrid } from "./runApi";
import { formatChange } from "./VariancePanel";

/**
 * N-02-T17 — wizard step 3: calculated stamp with the tables used, the variance panel (±15 %
 * vs the last run, new and leaving / terminated flagged, totals), the per-employee breakdown, the
 * summary rail with deductions by kind, the inline stale banner with Recalculate, and Submit for
 * approval (→ step 4; off with its reason when stale or without the permission; refusal shown).
 */
afterEach(() => vi.unstubAllGlobals());

const BASE = runUrl("org-1", RUN_ID);

interface Call {
  url: string;
  method: string;
}

function serve({
  run = calculatedRun(),
  grid = reviewGrid(),
  onAction,
}: {
  run?: PayRunSummary;
  grid?: RunGrid;
  onAction?: (action: string) => { status?: number; body: unknown };
} = {}) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method });
        if (url.startsWith(`${BASE}/lines?review=1`)) return { body: grid };
        if (method === "POST" && onAction) return onAction(url.slice(BASE.length + 1));
        return { body: run };
      }),
    ),
  );
  return calls;
}

async function openStep() {
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  return screen.findByRole("region", { name: "Variance vs last run (2026-24)" });
}

it("flags variances over ±15 %, new and terminated employees, with the totals", async () => {
  const calls = serve();
  const panel = await openStep();
  expect(calls.some((c) => c.url === `${BASE}/lines?review=1`)).toBe(true);
  expect(
    within(panel).getByText(
      "Flagged when net pay moves more than ±15 %, or the employee is new or leaving.",
    ),
  ).toBeInTheDocument();
  const totals = panel.querySelector("[data-variance-totals]")!;
  expect(totals.textContent).toContain("Gross: $8,000.00 → $9,019.22 (+12.7 %)");
  expect(totals.textContent).toContain("Net pay: $6,000.00 → $6,874.12 (+14.6 %)");
  const list = within(panel).getByRole("list", { name: "3 employees flagged" });
  const items = within(list)
    .getAllByRole("listitem")
    .map((li) => li.textContent);
  expect(items).toEqual([
    "Omar Haddad+21.4 %Net $2,187.12 → $2,655.37",
    "Julien TremblayNewNet — → $2,113.30",
    "Ryan O'ConnorTerminated November 20, 2026Net $1,402.20 → —",
  ]);
  // Maya moved 1.2 %: not flagged.
  expect(within(panel).queryByText(/Maya Chen/)).toBeNull();
  // The breakdown is on the same step.
  expect(screen.getByRole("table", { name: /Breakdown of 3 employees/ })).toBeInTheDocument();
  await expectNoAxeViolations(document.body);
});

it("stamps the calculation and fills the rail with deductions by kind and the tables", async () => {
  serve();
  await openStep();
  expect(document.querySelector("[data-calculated-stamp]")!.textContent).toMatch(
    /^Calculated Dec 7, 2026, .+ · T4127 July 2026$/,
  );
  const rail = document.querySelector<HTMLElement>("[data-summary-rail]")!;
  await waitFor(() => expect(rail.textContent).toContain("· CPP/QPP$440.02"));
  expect(rail.textContent).toContain("· EI/QPIP$149.86");
  expect(rail.textContent).toContain("· Income tax$1,535.22");
  expect(rail.textContent).toContain("· Other deductions$20.00");
  expect(rail.querySelector("[data-rail-tables]")!.textContent).toBe("Tables: T4127 July 2026");
});

it("submits for approval and moves to step 4", async () => {
  const calls = serve({
    onAction: (action) =>
      action === "submit" ? { body: submittedRun() } : { status: 500, body: {} },
  });
  await openStep();
  expect(screen.getByText("Approvers are notified when the run is submitted.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Submit for approval ›" }));
  await waitFor(() =>
    expect(screen.getByRole("listitem", { current: "step" })).toHaveTextContent("Approve"),
  );
  expect(calls.filter((c) => c.method === "POST").map((c) => c.url)).toEqual([`${BASE}/submit`]);
});

it("a refusal is shown as worded", async () => {
  serve({
    onAction: () => ({
      status: 409,
      body: { code: "payroll.run.stale", detail: "This run must be recalculated first." },
    }),
  });
  await openStep();
  await userEvent.click(screen.getByRole("button", { name: "Submit for approval ›" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This run must be recalculated first.",
  );
});

it("stale: inline banner, submit off with the reason, Recalculate refreshes", async () => {
  let recalculated = false;
  const calls = serve({
    run: calculatedRun({ stale: true }),
    onAction: (action) => {
      if (action === "calculate") recalculated = true;
      return { body: calculatedRun() };
    },
  });
  await openStep();
  const banner = document.querySelector<HTMLElement>("[data-stale-banner]")!;
  expect(banner).toHaveTextContent(
    "This run changed after it was calculated. Recalculate it before submitting it for approval.",
  );
  const submit = screen.getByRole("button", { name: "Submit for approval ›" });
  expect(submit).toBeDisabled();
  expect(submit).toHaveAccessibleDescription("Recalculate first: the figures are out of date.");
  await userEvent.click(within(banner).getByRole("button", { name: "Recalculate" }));
  await waitFor(() => expect(recalculated).toBe(true));
  await waitFor(() => expect(document.querySelector("[data-stale-banner]")).toBeNull());
  expect(screen.getByRole("button", { name: "Submit for approval ›" })).toBeEnabled();
  expect(calls.filter((c) => c.url === `${BASE}/lines?review=1`).length).toBe(2);
});

it("without the permission, submit is off with the reason", async () => {
  serve({ run: calculatedRun({ can: { approve: true, post: false, prepare: false } }) });
  await openStep();
  expect(screen.getByRole("button", { name: "Submit for approval ›" })).toHaveAccessibleDescription(
    "You can review this run but not submit it.",
  );
});

it("first run of a schedule: nothing to compare, new employees still flagged", async () => {
  serve({
    grid: reviewGrid({
      review: variance({
        previous: null,
        departed: [],
        lines: {
          "line-julien": { previous: null, net_change: null, gross_change: null, flags: ["new"] },
        },
        flagged: 1,
      }),
    }),
  });
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  const panel = await screen.findByRole("region", { name: "Variance" });
  expect(panel).toHaveTextContent(/There's no earlier approved run on this schedule/);
  expect(within(panel).getByRole("list", { name: "1 employee flagged" })).toHaveTextContent(
    "Julien TremblayNew",
  );
});

it("nothing flagged says so", async () => {
  serve({ grid: reviewGrid({ review: variance({ lines: {}, departed: [], flagged: 0 }) }) });
  const panel = await openStep();
  expect(panel.querySelector("[data-variance-none]")).toHaveTextContent(
    "Nothing to flag: no employee's net pay moved more than ±15 % since run 2026-24, and nobody is new or leaving.",
  );
});

it("formats the change with its sign in the locale", () => {
  expect(formatChange("en-CA", "21.4")).toBe("+21.4");
  expect(formatChange("en-CA", "-20.0")).toBe("-20.0");
  expect(formatChange("fr-CA", "21.4")).toBe("+21,4");
  expect(formatChange("en-CA", "0.0")).toBe("0.0");
});
