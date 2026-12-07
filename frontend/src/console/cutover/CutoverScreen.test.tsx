import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { actionsFor, elapsedMinutes, type Checklist, type CutoverStep } from "./api";
import { CutoverScreen } from "./CutoverScreen";

/** T-05-T02 — the cut-over checklist screen: gate, steps with timers, actions, notes, refusals. */
const step = (key: string, extra: Partial<CutoverStep> = {}): CutoverStep => ({
  key,
  phase: key === "CO-00" ? "Gate" : "Deploy",
  title: key === "CO-00" ? "Go/no-go" : "Deploy release tag v1.0.0 to production",
  owner_role: key === "CO-00" ? "Project lead" : "DevOps",
  owner_name: "",
  planned_minutes: key === "CO-00" ? 30 : 20,
  actual_minutes: null,
  check: "Health green",
  rollback: "Redeploy the previous tag",
  status: "pending",
  note: "",
  started_at: null,
  finished_at: null,
  started_by: null,
  finished_by: null,
  ...extra,
});

afterEach(() => vi.unstubAllGlobals());

function serve(checklist: Checklist, permissions: string[], refuse = false) {
  const fetcher = vi.fn(
    serveJson((url, init) => {
      if (url.endsWith("/platform/me"))
        return { body: { id: "u", name: "Lead", email: "l@numo9.ca", permissions } };
      if (url.endsWith("/platform/cutover")) return { body: checklist };
      if (refuse)
        return {
          status: 409,
          body: { code: "golive.gate_open", detail: "Record the go/no-go decision (CO-00) first." },
        };
      const body = JSON.parse(String(init?.body ?? "{}")) as { note?: string };
      return { body: step("CO-03", { status: "rolled_back", note: body.note ?? "" }) };
    }),
  );
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}

const running: Checklist = {
  steps: [
    step("CO-00", { status: "done", actual_minutes: 25, started_by: "Lead", finished_by: "Lead" }),
    step("CO-03", {
      status: "running",
      started_at: "2026-12-11T18:00:00Z",
      started_by: "Dev Ops",
      owner_name: "Sam",
    }),
  ],
  gate: "done",
  planned_minutes: 50,
  actual_minutes: 25,
  done: 1,
};

it("shows the gate, totals, owners, live timer and the actions of each status", async () => {
  serve(running, ["platform.console.view", "platform.cutover.manage"]);
  const now = () => new Date("2026-12-11T18:12:30Z").getTime();
  const { container } = renderWithIntl(
    <ConsoleFrame current="/console/cutover">
      <CutoverScreen now={now} />
    </ConsoleFrame>,
  );
  expect(await screen.findByText("Go decided: run the steps in order.")).toBeInTheDocument();
  expect(
    screen.getByText("1 of 2 steps closed · planned 50 min · actual so far 25 min"),
  ).toBeInTheDocument();
  const deploy = container.querySelector('[data-step="CO-03"]') as HTMLElement;
  expect(within(deploy).getByText("Sam (DevOps)")).toBeInTheDocument();
  expect(within(deploy).getByText("20 min / running 12 min")).toBeInTheDocument();
  expect(within(deploy).getByRole("button", { name: "Mark done CO-03" })).toBeInTheDocument();
  expect(within(deploy).getByRole("button", { name: "Roll back CO-03" })).toBeInTheDocument();
  const gate = container.querySelector('[data-step="CO-00"]') as HTMLElement;
  expect(within(gate).getByText("30 min / 25 min")).toBeInTheDocument();
  expect(within(gate).getByText("Started by Lead, closed by Lead")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("asks for a note before rolling back and sends it", async () => {
  const fetcher = serve(running, ["platform.console.view", "platform.cutover.manage"]);
  renderWithIntl(
    <ConsoleFrame current="/console/cutover">
      <CutoverScreen />
    </ConsoleFrame>,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Roll back CO-03" }));
  const dialog = await screen.findByRole("dialog", { name: "Roll back CO-03" });
  const confirm = within(dialog).getByRole("button", { name: "Confirm" });
  expect(confirm).toBeDisabled();
  await userEvent.type(
    within(dialog).getByLabelText("What was done and why (required)"),
    "Health gate failed",
  );
  await userEvent.click(confirm);
  await waitFor(() =>
    expect(fetcher).toHaveBeenCalledWith(
      "/api/v1/platform/cutover/CO-03/roll-back",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ note: "Health gate failed" }),
      }),
    ),
  );
  expect(await screen.findByText("CO-03: rolled back.")).toBeInTheDocument();
});

it("shows the server's refusal on the step and the gate banner while no-go", async () => {
  serve(
    {
      steps: [step("CO-00"), step("CO-03")],
      gate: "pending",
      planned_minutes: 50,
      actual_minutes: 0,
      done: 0,
    },
    ["platform.console.view", "platform.cutover.manage"],
    true,
  );
  renderWithIntl(
    <ConsoleFrame current="/console/cutover">
      <CutoverScreen />
    </ConsoleFrame>,
  );
  expect(
    await screen.findByText(/Go\/no-go not decided: no step can start before CO-00 is done\./),
  ).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Start CO-03" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Record the go/no-go decision (CO-00) first.",
  );
});

it("is read-only without the cut-over permission", async () => {
  serve(running, ["platform.console.view"]);
  renderWithIntl(
    <ConsoleFrame current="/console/cutover">
      <CutoverScreen />
    </ConsoleFrame>,
  );
  expect(await screen.findByText(/running it needs the cut-over permission/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /CO-03/ })).not.toBeInTheDocument();
});

it("offers the actions each status allows and computes timers", () => {
  expect(actionsFor(step("CO-00"))).toEqual(["start"]);
  expect(actionsFor(step("CO-04"))).toEqual(["start", "skip"]);
  expect(actionsFor(step("CO-04", { status: "done" }))).toEqual(["roll-back"]);
  expect(actionsFor(step("CO-04", { status: "skipped" }))).toEqual([]);
  expect(actionsFor(step("CO-04", { status: "rolled_back" }))).toEqual(["reopen", "skip"]);
  expect(elapsedMinutes("2026-12-11T18:00:00Z", Date.parse("2026-12-11T18:59:59Z"))).toBe(59);
});
